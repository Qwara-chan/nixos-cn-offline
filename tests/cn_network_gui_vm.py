#!/usr/bin/env python3
"""Real QEMU with restricted mirror-only network. Only ever erase the empty CI-owned qcow2 disk.
Screenshots and OCR retained, fail closed if an expected wizard screen is absent.
No automatic install hooks are included in the distributed ISO.
"""
import csv,io,json,os,pathlib,re,shutil,socket,socketserver,select,threading,subprocess,sys,time
from PIL import Image,ImageOps
ISO=pathlib.Path(sys.argv[1]).resolve();OUT=pathlib.Path(sys.argv[2]).resolve();OUT.mkdir(parents=True,exist_ok=True)
DISK=OUT/'disposable-test.qcow2';SOCK=OUT/'qmp.sock';VARS=OUT/'OVMF_VARS.fd';CTRL=OUT/'qemu-serial.log'
assert ISO.is_file() and ISO.suffix=='.iso' and not DISK.exists()
code=pathlib.Path('/usr/share/OVMF/OVMF_CODE_4M.fd');vars=pathlib.Path('/usr/share/OVMF/OVMF_VARS_4M.fd')
if not code.exists():code=pathlib.Path('/usr/share/OVMF/OVMF_CODE.fd');vars=pathlib.Path('/usr/share/OVMF/OVMF_VARS.fd')
assert code.is_file() and vars.is_file();shutil.copyfile(vars,VARS)
subprocess.run(['qemu-img','create','-f','qcow2',str(DISK),'40G'],check=True)
assert DISK.is_file() and DISK.stat().st_size<10_000_000 and OUT in DISK.parents
receipt={'network':'restricted-mirror-proxy','disk':str(DISK.name),'guest_only':True,'steps':[],'iso':ISO.name,'result':'not passed'}
# CI-only direct TLS forwarding, no MITM and no general guest Internet route.
# Mirror requests that lose proxy env still use actual upstream TLS and original signatures.
RELAY_LOG=OUT/'mirror-relay.log';RELAY_LOCK=threading.Lock();relays=[]
class MirrorRelay(socketserver.BaseRequestHandler):
 def handle(self):
  remote=None;up=down=0;result='failed';name=self.server.mirror
  try:
   remote=socket.create_connection((name,443),timeout=20);result='connected'
   while True:
    ready,_,_=select.select([self.request,remote],[],[],120)
    if not ready:break
    for src in ready:
     data=src.recv(65536)
     if not data:return
     if src is remote:self.request.sendall(data);down+=len(data)
     else:remote.sendall(data);up+=len(data)
  except OSError:pass
  finally:
   if remote:remote.close()
   with RELAY_LOCK:
    with RELAY_LOG.open('a') as f:f.write(json.dumps(dict(destination=name+':443',result=result,up=up,down=down))+'\n')
class RelayServer(socketserver.ThreadingTCPServer):
 allow_reuse_address=True;daemon_threads=True
 def __init__(self,port,host):self.mirror=host;super().__init__(('127.0.0.1',port),MirrorRelay)
class VM:
 def start(self,installer):
  if SOCK.exists():SOCK.unlink()
  opts=['qemu-system-x86_64','-machine','q35,accel=kvm:tcg','-cpu','max' if not os.access('/dev/kvm',os.R_OK|os.W_OK) else 'host','-smp','4','-m','6144','-netdev','user,id=n0,restrict=on,guestfwd=tcp:10.0.2.100:3128-cmd:nc 127.0.0.1 3128,guestfwd=tcp:10.0.2.101:443-cmd:nc 127.0.0.1 3129,guestfwd=tcp:10.0.2.102:443-cmd:nc 127.0.0.1 3130','-device','virtio-net-pci,netdev=n0','-display','none','-vga','virtio','-device','qemu-xhci','-device','usb-tablet','-drive',f'if=pflash,format=raw,readonly=on,file={code}','-drive',f'if=pflash,format=raw,file={VARS}','-drive',f'file={DISK},format=qcow2,if=none,id=testdrive','-device','virtio-blk-pci,drive=testdrive,serial=CI_CN_TEST_DISK','-qmp',f'unix:{SOCK},server=on,wait=off','-serial',f'file:{CTRL}','-no-reboot']
  if installer:opts+=['-cdrom',str(ISO),'-boot','d']
  else:opts+=['-boot','c']
  self.p=subprocess.Popen(opts,stdout=open(OUT/'qemu-stdout.log','ab'),stderr=subprocess.STDOUT);self.socket=socket.socket(socket.AF_UNIX);end=time.monotonic()+25
  while time.monotonic()<end:
   try:self.socket.connect(str(SOCK));break
   except (FileNotFoundError,ConnectionRefusedError):time.sleep(.5)
   if self.p.poll() is not None:raise RuntimeError(f'QEMU exited {self.p.returncode}')
  else:raise RuntimeError('QMP unavailable')
  self.file=self.socket.makefile('rwb',buffering=0);self.file.readline();self.cmd('qmp_capabilities')
 def cmd(self,name,args=None):
  self.file.write((json.dumps({'execute':name,**({'arguments':args} if args else {})})+'\n').encode())
  while True:
   line=self.file.readline();assert line,'QMP disconnected';r=json.loads(line)
   if 'error' in r:raise RuntimeError(r['error'])
   if 'return' in r:return r['return']
 def screenshot(self,label):
  ppm=OUT/(label+'.ppm');png=OUT/(label+'.png');self.cmd('screendump',{'filename':str(ppm)});img=Image.open(ppm);self.wh=img.size;img.save(png);ppm.unlink();return png
 def see(self,label):
  p=self.screenshot(label);psm='11'
  # Only the installed-shell health witness uses enlarged black-on-white OCR.
  # Preserve the original screenshot and exact full-line success criterion.
  if label.startswith('health'):
   im=ImageOps.invert(ImageOps.grayscale(Image.open(p).convert('RGB')))
   im=im.resize((im.width*3,im.height*3),Image.Resampling.NEAREST)
   p=OUT/(label+'-ocr.png');im.save(p);psm='6'
  r=subprocess.run(['tesseract',str(p),'stdout','--psm',psm,'tsv'],capture_output=True,text=True,check=True);d=list(csv.DictReader(io.StringIO(r.stdout),delimiter='\t'));rows=[]
  for key in sorted({tuple(x[k] for k in ('block_num','par_num','line_num')) for x in d if x.get('text','').strip()}):
   group=[x for x in d if tuple(x[k] for k in ('block_num','par_num','line_num'))==key and x.get('text','').strip()]
   if not group:continue
   x=min(int(a['left']) for a in group);y=min(int(a['top']) for a in group);w=max(int(a['left'])+int(a['width']) for a in group)-x;h=max(int(a['top'])+int(a['height']) for a in group)-y;rows.append((' '.join(a['text'] for a in group),x,y,w,h))
  (OUT/(label+'.txt')).write_text('\n'.join(f'{t} [{x},{y},{w},{h}]' for t,x,y,w,h in rows));return rows
 def wait(self,label,pattern,timeout=180):
  end=time.monotonic()+timeout;last=None
  while time.monotonic()<end:
   if self.p.poll() is not None:raise RuntimeError(f'VM exited {self.p.returncode}')
   rows=self.see(label+'-latest');last=rows;t='\n'.join(x[0] for x in rows)
   if re.search(pattern,t,re.I|re.M):
    self.screenshot(label);receipt['steps'].append({'stage':label,'matched':pattern});return rows
   time.sleep(4)
  raise RuntimeError(f'{label}: expected {pattern!r}, got {last!r}')
 def click(self,x,y):
  w,h=self.wh;assert 0<=x<w and 0<=y<h
  self.cmd('input-send-event',{'events':[{'type':'abs','data':{'axis':'x','value':int(x*32767/w)}},{'type':'abs','data':{'axis':'y','value':int(y*32767/h)}},{'type':'btn','data':{'down':True,'button':'left'}}]});self.cmd('input-send-event',{'events':[{'type':'btn','data':{'down':False,'button':'left'}}]});time.sleep(.45)
 def click_text(self,rows,pattern,prefer_bottom=False):
  found=[r for r in rows if re.search(pattern,r[0],re.I)];assert found,(pattern,rows);_,x,y,w,h=sorted(found,key=lambda r:r[2],reverse=prefer_bottom)[0];self.click(x+w//2,y+h//2)
 def keys(self,seq):self.cmd('human-monitor-command',{'command-line':'sendkey '+seq+' 120'});time.sleep(.32)
 def text(self,s):
  special={' ':'spc','-':'minus','_':'shift-minus','.':'dot','/':'slash',':':'shift-semicolon','=':'equal','&':'shift-7','!':'shift-1','@':'shift-2','>':'shift-dot','<':'shift-comma','|':'shift-backslash','"':'shift-apostrophe',"'":'apostrophe','(':'shift-9',')':'shift-0','$':'shift-4',';':'semicolon'}
  for c in s:
   if c.isupper():self.keys('shift-'+c.lower())
   elif c.isalnum():self.keys(c)
   else:self.keys(special[c])
 def next(self,rows):
  if any(re.search(r'Installation cannot continue|not enough drive space',r[0],re.I) for r in rows):raise RuntimeError(f'Installer requirement failure: {rows!r}')
  found=[r for r in rows if re.fullmatch(r'Next',r[0],re.I)];assert len(found)==1,('Expected exactly one Next button',rows)
  self.click_text(rows,r'^Next$');time.sleep(1)
 def stop(self):
  try:self.cmd('quit')
  except Exception:pass
  try:self.p.wait(timeout=15)
  except subprocess.TimeoutExpired:self.p.terminate();self.p.wait(timeout=10)
  self.socket.close()
vm=VM();password='citrus4829';username='alice'
try:
 proxy=subprocess.Popen([sys.executable,'-u',str(pathlib.Path(__file__).with_name('mirror_proxy.py'))],stdout=open(OUT/'mirror-proxy.log','w'),stderr=subprocess.STDOUT)
 time.sleep(1);assert proxy.poll() is None
 for port,host in ((3129,'mirrors.tuna.tsinghua.edu.cn'),(3130,'mirrors.ustc.edu.cn')):
  srv=RelayServer(port,host);relays.append(srv);threading.Thread(target=srv.serve_forever,daemon=True).start()
 vm.start(True)
 vm.wait('live-boot',r'Welcome|Install NixOS|NixOS Installer|Activities',360)
 # Configure only this disposable test session via standard systemd and shell.
 # Restrict QEMU to the forwarder: no ordinary Internet egress.
 vm.keys('ctrl-alt-f3')
 rows=vm.wait('live-tty',r'login:|nixos@|nixos\$',120)
 if any('login:' in r[0].lower() and 'automatic login' not in r[0].lower() for r in rows) and not any('nixos@' in r[0].lower() for r in rows):vm.text('nixos');vm.keys('ret')
 vm.wait('live-shell',r'nixos@|nixos\$',60)
 # Only change this disposable live guest, NOT the distributed ISO or target configuration.
 vm.text('sudo cp /etc/hosts /tmp/cn-test-hosts');vm.keys('ret');time.sleep(1)
 for addr,host in (('10.0.2.101','mirrors.tuna.tsinghua.edu.cn'),('10.0.2.102','mirrors.ustc.edu.cn')):
  vm.text('echo '+addr+' '+host+' | sudo tee -a /tmp/cn-test-hosts');vm.keys('ret');time.sleep(1)
 vm.text('sudo mount --bind /tmp/cn-test-hosts /etc/hosts');vm.keys('ret');time.sleep(1)
 vm.text('curl --noproxy mirrors.tuna.tsinghua.edu.cn -fsS --max-time 40 https://mirrors.tuna.tsinghua.edu.cn/nix-channels/store/nix-cache-info');vm.keys('ret')
 vm.wait('direct-tls-cache-info',r'StoreDir: /nix/store',100)
 direct=[json.loads(l) for l in RELAY_LOG.read_text().splitlines() if l.startswith('{')]
 assert any(x['destination']=='mirrors.tuna.tsinghua.edu.cn:443' and x['result']=='connected' and x['down']>0 for x in direct),direct
 receipt['direct_tls_relay_verified']=True
 vm.text('curl --noproxy cache.nixos.org -fsS --max-time 15 https://cache.nixos.org/nix-cache-info || echo DIRECTBLOCKED');vm.keys('ret');vm.wait('direct-official-denied',r'^DIRECTBLOCKED$',40)
 receipt['network_transport']='restricted QEMU guestfwd: allow-listed CONNECT plus host-mapped direct TLS to two mirrors'
 proxyurl='http://10.0.2.100:3128'
 vm.text('sudo systemctl set-environment http_proxy='+proxyurl+' https_proxy='+proxyurl+' && sudo systemctl restart nix-daemon');vm.keys('ret')
 time.sleep(5)
 vm.text('export https_proxy='+proxyurl+' http_proxy='+proxyurl);vm.keys('ret')
 vm.text('curl -fsS --max-time 40 https://mirrors.tuna.tsinghua.edu.cn/nix-channels/store/nix-cache-info || curl -fsS --max-time 40 https://mirrors.ustc.edu.cn/nix-channels/store/nix-cache-info');vm.keys('ret')
 vm.wait('mirror-cache-info',r'StoreDir: /nix/store',100)
 vm.text('curl -fsS --max-time 15 https://cache.nixos.org/nix-cache-info || echo OFFICIAL_BLOCKED');vm.keys('ret')
 vm.wait('official-blocked',r'^OFF\s*ICIAL\s*_\s*BLOCKED$',40)
 probe_entries=[json.loads(l) for l in (OUT/'mirror-proxy.log').read_text().splitlines() if l.startswith('{')]
 assert any(x['destination']=='cache.nixos.org:443' and x['result']=='rejected' and x['down']==0 for x in probe_entries), 'Official-cache denial missing from proxy audit'
 assert any(x['destination'] in ('mirrors.tuna.tsinghua.edu.cn:443','mirrors.ustc.edu.cn:443') and x['result']=='connected' and x['down']>0 for x in probe_entries), 'Domestic cache probe missing from proxy audit'
 receipt['official_proxy_denial_verified']=True
 receipt['mirror_probe']=True
 vm.keys('ctrl-alt-f1')
 try:gui=vm.wait('gui-return',r'Activities|Install NixOS|NixOS Installer|Search|Next|Welcome to the NixOS installer',25)
 except RuntimeError:
  vm.keys('ctrl-alt-f2');gui=vm.wait('gui-return',r'Activities|Install NixOS|NixOS Installer|Search|Next|Welcome to the NixOS installer',60)
 # The live ISO ordinarily autostarts Calamares. Do not open a competing instance
 # after the switch back from the test TTY; two instances can lock the test disk.
 if any(re.search(r'Welcome to the NixOS installer|NixOS Installer|^Next$',r[0],re.I) for r in gui):
  print('Reusing existing installer window',flush=True)
 else:
  vm.keys('alt-f2');vm.text('env https_proxy='+proxyurl+' http_proxy='+proxyurl+' calamares');vm.keys('ret')
  print('Opened installer once from desktop',flush=True)
 rows=vm.wait('welcome',r'Welcome to the NixOS installer',220);vm.next(rows)
 rows=vm.wait('locale',r'Region:|Zone:|system language will be set',120);vm.next(rows)
 rows=vm.wait('keyboard',r'Keyboard model:|Generic 105-key PC',120);vm.next(rows)
 rows=vm.wait('users',r'What is your name|Full name|Username|What name',120)
 # NixOS 26.11 Calamares actual Users screen has no hostname field here.
 # Anchor each field to the observed label, not Tab order, which includes checkboxes.
 rows=vm.wait('users-ready',r'Choose a password for the adm',60)
 def field(pattern,offset_x,value):
  match=[r for r in rows if re.search(pattern,r[0],re.I)]
  assert len(match)==1,(pattern,rows)
  _,x,y,w,h=match[0]
  vm.click(x+offset_x,y+27);time.sleep(.45);vm.keys('ctrl-a');vm.text(value);time.sleep(.5)
 field(r'What is your name',70,'CN Check')
 field(r'What name do you want to use to log in',70,username)
 field(r'Choose a password to keep your account safe',70,password)
 field(r'Choose a password to keep your account safe',270,password)
 # Exercise the actual same-password checkbox to avoid unnecessary duplicate typing.
 rows=vm.see('user-password-typed')
 vm.click_text(rows,r'Use the same password for the administrator account');time.sleep(1)
 rows=vm.wait('users-filled',r'\balice\b',45)
 assert not any(re.search(r'passwords do not match|password is too short',r[0],re.I) for r in rows),rows
 vm.next(rows)
 rows=vm.wait('desktop',r'GNOME|Plasma|No desktop',100);vm.click_text(rows,r'\bPlasma\b');vm.next(rows)
 rows=vm.wait('unfree',r'Allow unfree software',100);vm.next(rows)
 rows=vm.wait('partition',r'Erase disk|Manual partition',150)
 # Only this brand-new QCOW2 is attached to this isolated VM; no host disk access.
 vm.click_text(rows,r'Erase disk');rows=vm.wait('partition-selected',r'Erase disk|Next',30);vm.next(rows)
 rows=vm.wait('summary',r'Erase disk /dev/vda|Creating new GPT',100);vm.click_text(rows,r'\bInstall\b',True)
 # Match the modal control exactly; the underlying Summary also has an Install button.
 rows=vm.wait('confirm-explicit-erase',r'^Install Now$',45)
 assert any(re.search(r'Continue with Installation|make changes to your disk',r[0],re.I) for r in rows),rows
 buttons=[r for r in rows if re.fullmatch(r'Install Now',r[0],re.I)];assert len(buttons)==1,rows
 assert DISK.is_file() and OUT in DISK.parents and receipt['guest_only']
 vm.click_text(rows,r'^Install Now$')
 # Fail promptly if the modal is still open instead of waiting an hour.
 confirm_deadline=time.monotonic()+90
 while time.monotonic()<confirm_deadline:
  rows=vm.see('confirm-after-click')
  if not any(re.search(r'^Install Now$|Continue with Installation',r[0],re.I) for r in rows):
   receipt['steps'].append({'stage':'confirm-dialog-dismissed'});print('Explicit disposable disk install confirmation dismissed',flush=True);break
  time.sleep(3)
 else:raise RuntimeError(f'Explicit install confirmation did not close: {rows!r}')
 rows=vm.wait('install-complete',r'All done|Installation complete|Restart now|Installation Failed|nixos-install failed',3600)
 # Preserve the original fail-closed gate, but collect complete guest logs before teardown.
 if not any(re.search(r'All done|Installation complete|Restart now',x[0],re.I) for x in rows):
  try:
   vm.keys('ctrl-alt-f3')
   vm.wait('failure-tty',r'nixos@|nixos\$',60)
   # Explicitly redirect from the disposable guest into QEMU's CI-only serial sink.
   diagnostic="sudo sh -c '(echo CN_DIAG_BEGIN; journalctl -b -u nix-daemon --no-pager -n 180; tail -n 220 /var/log/Calamares.log /var/log/calamares.log /root/.cache/calamares/session.log /home/nixos/.cache/calamares/session.log; echo CN_DIAG_END) >/dev/ttyS0 2>&1'"
   vm.text(diagnostic);vm.keys('ret')
   deadline=time.monotonic()+90
   while time.monotonic()<deadline:
    if CTRL.exists() and 'CN_DIAG_END' in CTRL.read_text(errors='replace'):break
    time.sleep(2)
   serial=CTRL.read_text(errors='replace') if CTRL.exists() else ''
   if 'CN_DIAG_BEGIN' in serial:
    # Only actual disposable-guest diagnostics; never emit arbitrary environment variables.
    observed=serial.split('CN_DIAG_BEGIN',1)[-1].split('CN_DIAG_END',1)[0]
    (OUT/'guest-install-failure.log').write_text(observed)
    lines=[line for line in observed.splitlines() if re.search(r'error|warning|failed|cannot|could not|unable|denied|substitut|narinfo|building|copying',line,re.I)]
    print('GUEST FAILURE DIAGNOSTICS:', '\n'.join(lines[-120:]),flush=True)
   else:print('Guest diagnostic serial marker missing',flush=True)
  except Exception as exc:print('Guest diagnostic collection failed:',repr(exc),flush=True)
 # Verify completion, not early slideshow. Require explicit done text.
 assert any(re.search(r'All done|Installation complete|Restart now',x[0],re.I) for x in rows),rows
 print('Graphical installation completion screen verified; starting a fresh VM without the ISO',flush=True)
 time.sleep(5);vm.stop();vm.start(False)
 # A generic NixOS splash is not proof that getty is ready. Reissue VT switch
 # only while no login prompt is visible, allowing firmware, bootloader and
 # graphical startup to finish. Never treat OCR or a timeout as a pass.
 deadline=time.monotonic()+420;last=None
 while time.monotonic()<deadline:
  if vm.p.poll() is not None:raise RuntimeError(f'Installed VM exited {vm.p.returncode}')
  last=vm.see('installed-tty-before-switch')
  if any(re.search(r'\blogin\s*:',r[0],re.I) for r in last):break
  vm.keys('ctrl-alt-f3')
  try:
   last=vm.wait('installed-tty',r'\blogin\s*:',20);break
  except RuntimeError as exc:
   if 'VM exited' in str(exc):raise
   print('Waiting for installed getty:',str(exc)[:500],flush=True)
 else:
  print('Installed boot serial tail:',CTRL.read_text(errors='replace')[-12000:] if CTRL.exists() else '(empty)',flush=True)
  raise RuntimeError(f'Installed getty did not become ready: {last!r}')
 print('Installed disk getty observed; testing normal account and health',flush=True)
 vm.text(username);vm.keys('ret');vm.wait('password',r'Password:',30);vm.text(password);vm.keys('ret');vm.wait('shell',r'alice@|alice\$|\$',40)
 # Use separate quoted plain words so the OCR witness is legible, while
 # the exact standalone success phrase never occurs in the typed command.
 cmd="nixos-version && id && test -f /etc/nixos/cn-defaults.nix && systemctl is-active display-manager && systemctl is-enabled nix-gc.timer && nix-instantiate --find-file nixpkgs && grep -q mirrors.tuna /etc/nix/nix.conf && grep -q cache.nixos.org /etc/nix/nix.conf && echo 'SYSTEM' 'HEALTH' 'PASSED'"
 vm.text(cmd);vm.keys('ret');rows=vm.wait('health',r'^SYSTEM\s+HEALTH\s+PASSED$',180)
 print('Installed system health witness:',[r[0] for r in rows if re.fullmatch(r'SYSTEM\s+HEALTH\s+PASSED',r[0],re.I)],flush=True)
 entries=[json.loads(l) for l in (OUT/'mirror-proxy.log').read_text().splitlines() if l.startswith('{')]
 relay_entries=[json.loads(l) for l in RELAY_LOG.read_text().splitlines() if l.startswith('{')]
 receipt['proxy_transferred_bytes']=sum(x['down'] for x in entries if x['result']=='connected')
 receipt['direct_relay_transferred_bytes']=sum(x['down'] for x in relay_entries if x['result']=='connected')
 receipt['mirror_transferred_bytes']=receipt['proxy_transferred_bytes']+receipt['direct_relay_transferred_bytes'];assert receipt['mirror_transferred_bytes']>1000000, 'No substantial domestic cache downloads observed'
 receipt['result']='passed';receipt['checks']=['restricted mirror-only network, official cache blocked','Calamares graphical partition and explicit confirmation','chosen Plasma desktop','installation complete','reboot from installed disk','normal account login','NixOS version and display manager','Nixpkgs eval and installed cache settings','GC timer','CN config installed']
finally:
 (OUT/'receipt.json').write_text(json.dumps(receipt,indent=2));
 try:vm.stop()
 except Exception:pass
 try:proxy.terminate();proxy.wait(timeout=10)
 except Exception:pass
 for srv in relays:
  try:srv.shutdown();srv.server_close()
  except Exception:pass
 # Disposable disk never published, screenshots and logs retained only.

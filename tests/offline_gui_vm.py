#!/usr/bin/env python3
"""Real QEMU, no NIC. Only ever erase the empty CI-owned qcow2 disk.
Screenshots and OCR retained, fail closed if an expected wizard screen is absent.
No automatic install hooks are included in the distributed ISO.
"""
import csv,io,json,os,pathlib,re,shutil,socket,subprocess,sys,time
from PIL import Image
ISO=pathlib.Path(sys.argv[1]).resolve();OUT=pathlib.Path(sys.argv[2]).resolve();OUT.mkdir(parents=True,exist_ok=True)
DISK=OUT/'disposable-test.qcow2';SOCK=OUT/'qmp.sock';VARS=OUT/'OVMF_VARS.fd';CTRL=OUT/'qemu-serial.log'
assert ISO.is_file() and ISO.suffix=='.iso' and not DISK.exists()
code=pathlib.Path('/usr/share/OVMF/OVMF_CODE_4M.fd');vars=pathlib.Path('/usr/share/OVMF/OVMF_VARS_4M.fd')
if not code.exists():code=pathlib.Path('/usr/share/OVMF/OVMF_CODE.fd');vars=pathlib.Path('/usr/share/OVMF/OVMF_VARS.fd')
assert code.is_file() and vars.is_file();shutil.copyfile(vars,VARS)
subprocess.run(['qemu-img','create','-f','qcow2',str(DISK),'40G'],check=True)
assert DISK.is_file() and DISK.stat().st_size<10_000_000 and OUT in DISK.parents
receipt={'network':'-nic none','disk':str(DISK.name),'guest_only':True,'steps':[],'iso':ISO.name,'result':'not passed'}
class VM:
 def start(self,installer):
  if SOCK.exists():SOCK.unlink()
  opts=['qemu-system-x86_64','-machine','q35,accel=kvm:tcg','-cpu','max' if not os.access('/dev/kvm',os.R_OK|os.W_OK) else 'host','-smp','4','-m','6144','-nic','none','-display','none','-vga','virtio','-device','qemu-xhci','-device','usb-tablet','-drive',f'if=pflash,format=raw,readonly=on,file={code}','-drive',f'if=pflash,format=raw,file={VARS}','-drive',f'file={DISK},format=qcow2,if=virtio,serial=CI_OFFLINE_TEST_DISK','-qmp',f'unix:{SOCK},server=on,wait=off','-serial',f'file:{CTRL}','-no-reboot']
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
  p=self.screenshot(label);r=subprocess.run(['tesseract',str(p),'stdout','--psm','11','tsv'],capture_output=True,text=True,check=True);d=list(csv.DictReader(io.StringIO(r.stdout),delimiter='\t'));rows=[]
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
  self.cmd('input-send-event',{'events':[{'type':'abs','data':{'axis':'x','value':int(x*32767/w)}},{'type':'abs','data':{'axis':'y','value':int(y*32767/h)}},{'type':'btn','data':{'down':True,'button':'left'}}]});self.cmd('input-send-event',{'events':[{'type':'btn','data':{'down':False,'button':'left'}}]})
 def click_text(self,rows,pattern,prefer_bottom=False):
  found=[r for r in rows if re.search(pattern,r[0],re.I)];assert found,(pattern,rows);_,x,y,w,h=sorted(found,key=lambda r:r[2],reverse=prefer_bottom)[0];self.click(x+w//2,y+h//2)
 def keys(self,seq):self.cmd('human-monitor-command',{'command-line':'sendkey '+seq+' 40'});time.sleep(.09)
 def text(self,s):
  special={' ':'spc','-':'minus','_':'shift-minus','.':'dot','/':'slash',':':'shift-semicolon','=':'equal','&':'shift-7','!':'shift-1','@':'shift-2','>':'shift-dot','<':'shift-comma','|':'shift-backslash','"':'shift-apostrophe',"'":'apostrophe','(':'shift-9',')':'shift-0'}
  for c in s:
   if c.isupper():self.keys('shift-'+c.lower())
   elif c.isalnum():self.keys(c)
   else:self.keys(special[c])
 def next(self,rows):self.click_text(rows,r'\bNext\b',True);time.sleep(1)
 def stop(self):
  try:self.cmd('quit')
  except Exception:pass
  try:self.p.wait(timeout=15)
  except subprocess.TimeoutExpired:self.p.terminate();self.p.wait(timeout=10)
  self.socket.close()
vm=VM();password='OfflineTest42';username='offlinecheck'
try:
 vm.start(True)
 # Installer is stock GNOME live autostart. If launcher is not open, launch the stock executable.
 rows=vm.wait('live-boot',r'Welcome|Install NixOS|NixOS Installer|Activities',360)
 if not any(re.search('Welcome|NixOS Installer',x[0],re.I) for x in rows):
  vm.keys('alt-f2');vm.text('calamares');vm.keys('ret')
 rows=vm.wait('welcome',r'Welcome|Welcome to',220);vm.next(rows)
 rows=vm.wait('locale',r'Region|Zone|Location',120);vm.next(rows)
 rows=vm.wait('keyboard',r'Keyboard|Layout',120);vm.next(rows)
 rows=vm.wait('users',r'What is your name|Full name|Username|What name',120)
 # The Calamares users page uses ordered Qt fields: full name, login, hostname,
 # password and confirmation. Focus first field with Tab, then explicit traversal.
 # Determine the first field geometry from label near the full-name field.
 label=next(r for r in rows if re.search(r'What is your name|Full name|Your name',r[0],re.I));_,xx,yy,ww,hh=label
 vm.click(min(vm.wh[0]-100,max(xx+ww+65,int(vm.wh[0]*.66))),yy+hh//2)
 vm.keys('ctrl-a');vm.text('Offline Check');vm.keys('tab');vm.keys('ctrl-a');vm.text(username);vm.keys('tab');vm.keys('ctrl-a');vm.text('offline-test');vm.keys('tab');vm.text(password);vm.keys('tab');vm.text(password)
 rows=vm.wait('users-filled',r'offlinecheck|offline-test',30);vm.next(rows)
 rows=vm.wait('desktop',r'GNOME|Plasma|No desktop',100);vm.click_text(rows,r'\bPlasma\b');vm.next(rows)
 rows=vm.wait('partition',r'Erase disk|Manual partition',150)
 # Only this brand-new QCOW2 is attached to this isolated VM; no host disk access.
 vm.click_text(rows,r'Erase disk');rows=vm.wait('partition-selected',r'Erase disk|Next',30);vm.next(rows)
 rows=vm.wait('summary',r'Summary|Install|Erase disk',100);vm.click_text(rows,r'\bInstall\b',True)
 rows=vm.wait('confirm-explicit-erase',r'Install now|Are you sure|Changes|Continue|Install',30);vm.click_text(rows,r'Install now|\bInstall\b|\bContinue\b',True)
 rows=vm.wait('install-complete',r'All done|Installation complete|Restart now|Done',3600)
 # Verify completion, not early slideshow. Require explicit done text.
 assert any(re.search(r'All done|Installation complete|Restart now',x[0],re.I) for x in rows),rows
 time.sleep(5);vm.stop();vm.start(False)
 rows=vm.wait('installed-boot',r'Offline Check|offlinecheck|Login|Password|NixOS',420)
 vm.keys('ctrl-alt-f3');rows=vm.wait('installed-tty',r'login:',120);vm.text(username);vm.keys('ret');vm.wait('password',r'Password:',30);vm.text(password);vm.keys('ret');vm.wait('shell',r'offlinecheck|offline-test|\$',40)
 cmd='nixos-version && id && test -f /etc/nixos/cn-defaults.nix && systemctl is-active display-manager && systemctl is-enabled nix-gc.timer && nix-instantiate --find-file nixpkgs && echo CN_OFFLINE_VM_PASSED'
 vm.text(cmd);vm.keys('ret');vm.wait('health',r'^CN_OFFLINE_VM_PASSED$',180)
 receipt['result']='passed';receipt['checks']=['no NIC','Calamares graphical partition and explicit confirmation','chosen Plasma desktop','installation complete','reboot from installed disk','normal account login','NixOS version and display manager','offline Nixpkgs eval','GC timer','CN config installed']
finally:
 (OUT/'receipt.json').write_text(json.dumps(receipt,indent=2));
 try:vm.stop()
 except Exception:pass
 # Disposable disk never published, screenshots and logs retained only.

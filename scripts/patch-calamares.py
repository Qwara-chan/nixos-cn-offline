#!/usr/bin/env python3
"""Patch exact upstream Calamares extension; never select/erase disk automatically."""
import pathlib,sys,re,ast
out=pathlib.Path(sys.argv[1]);module=pathlib.Path(sys.argv[2]);main=out/'lib/calamares/modules/nixos/main.py';settings=out/'etc/calamares/settings.conf';welcome=out/'etc/calamares/modules/welcome.conf';chooser=out/'etc/calamares/modules/packagechooser.conf'
def one(s,old,new):
 assert s.count(old)==1, f'anchor count {s.count(old)}: {old!r}'
 return s.replace(old,new)
s=main.read_text();s=one(s,'      ./hardware-configuration.nix\n','      ./hardware-configuration.nix\n      ./cn-defaults.nix\n')
anchor='    # Write the configuration.nix file\n';s=one(s,anchor,anchor+'    libcalamares.utils.host_env_process_output(["cp", "/dev/stdin", root_mount_point + "/etc/nixos/cn-defaults.nix"], None, open("'+str(module)+'", encoding="utf8").read())\n')
s=one(s,'            "--no-root-passwd",','            "--no-root-passwd",\n            "--option", "substituters", "",\n            "--option", "fallback", "false",')
ast.parse(s);main.write_text(s)
s=settings.read_text();s=one(s,'prompt-install: false','prompt-install: true');s=one(s,'  - notesqml@unfree\n','');assert '  - users\n' in s and '  - packagechooser\n' in s and '  - partition\n' in s and '  - summary\n' in s;settings.write_text(s)
s=welcome.read_text();assert s.count('        - internet\n')==2;s=s.replace('        - internet\n','');s=re.sub(r'^    internetCheckUrl:.*\n','',s,flags=re.M);s=one(s,'requiredStorage: 10','requiredStorage: 24');welcome.write_text(s)
s=chooser.read_text();header,body=s.split('items:\n',1);matches=list(re.finditer(r'^    - id: (.+)\n',body,re.M));keep={'gnome','plasma6','""'};parts=[]
for i,m in enumerate(matches):
 if m.group(1).strip() in keep:parts.append(body[m.start():matches[i+1].start() if i+1<len(matches) else len(body)])
assert len(parts)==3 and 'default: gnome' in header;chooser.write_text(header+'items:\n'+''.join(parts))
print('Retained native GUI user/desktop/partition/summary, explicitly requires confirmation; 3 offline desktop options.')

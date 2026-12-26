#!/usr/bin/env python3
"""Fail closed against upstream anchor drift; preserve native installer choices."""
import pathlib, sys, ast
out=pathlib.Path(sys.argv[1]); module=pathlib.Path(sys.argv[2])
main=out/'lib/calamares/modules/nixos/main.py'
settings=out/'etc/calamares/settings.conf'
welcome=out/'etc/calamares/modules/welcome.conf'
def one(s,old,new):
    assert s.count(old)==1, f'anchor count {s.count(old)}: {old!r}'
    return s.replace(old,new)
s=main.read_text()
s=one(s,'      ./hardware-configuration.nix\n','      ./hardware-configuration.nix\n      ./cn-defaults.nix\n')
anchor='    # Write the configuration.nix file\n'
s=one(s,anchor,anchor+'    libcalamares.utils.host_env_process_output(["cp", "/dev/stdin", root_mount_point + "/etc/nixos/cn-defaults.nix"], None, open('+repr(str(module))+', encoding="utf8").read())\n')
s=one(s,'            "--no-root-passwd",','            "--no-root-passwd",\n            "--option", "substituters", "https://mirrors.tuna.tsinghua.edu.cn/nix-channels/store?priority=10 https://mirrors.ustc.edu.cn/nix-channels/store?priority=20 https://cache.nixos.org?priority=40",')
ast.parse(s);main.write_text(s)
s=settings.read_text();s=one(s,'prompt-install: false','prompt-install: true')
assert all('  - '+x+'\n' in s for x in ('users','packagechooser','notesqml@unfree','partition','summary'))
settings.write_text(s)
s=welcome.read_text()
s=one(s,'    internetCheckUrl: [ https://geoip.kde.org/v1/calamares, https://cache.nixos.org/ ]','    internetCheckUrl: [ https://mirrors.tuna.tsinghua.edu.cn/nix-channels/store/nix-cache-info, https://mirrors.ustc.edu.cn/nix-channels/store/nix-cache-info ]')
# Connectivity remains visible; an unreliable probe must not prevent a user proceeding.
s=one(s,'    required:\n        - storage\n        - ram\n        - internet','    required:\n        - storage\n        - ram')
welcome.write_text(s)
print('All stock desktop, account, unfree and partition choices preserved; explicit install confirmation enabled.')

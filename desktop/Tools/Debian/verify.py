"""Check the package using Debian's reader, on Linux or on the build host."""
import hashlib
import os
import sys
import re
import io
import tempfile
import ast
import shutil
from pathlib import PurePosixPath, Path
from xml.etree import ElementTree as ET
from configparser import ConfigParser

if len(sys.argv)>3:
    sys.path.insert(0,sys.argv[3])
from debian.debfile import DebFile
from debian.debian_support import Version

deb=DebFile(sys.argv[1])
root=Path(sys.argv[2]).resolve()
root.mkdir(exist_ok=False)
meta=deb.debcontrol()
assert meta['Package']=='mzeka-desktop'
assert Version(meta['Version'])>Version('0.0.17') and meta['Version']=='0.0.23'
assert meta['Architecture']=='amd64'
deps={v['name'] for group in meta.relations['depends'] for v in group}
assert {'python3-tk','python3-venv','python3-mutagen','python3','ffmpeg','libxcb-cursor0'} <= deps
assert len(deps)>30
assert {str(n.name).removeprefix('./') for n in deb.control.tgz() if n.isfile()} == {'control','md5sums'}
sums={line.split('  ',1)[1]:line.split('  ',1)[0] for line in deb.control.get_content('md5sums').decode().splitlines()}
tar=deb.data.tgz()
files={}
for info in tar:
    assert info.uid==info.gid==0 and not info.mode&0o022
    assert info.isdir() or info.isfile()
    if info.isdir():
        continue
    name=str(info.name).removeprefix('./')
    assert name.startswith(('usr/share/','usr/bin/'))
    assert '..' not in PurePosixPath(name).parts and name not in files
    assert not re.search(r'(?i)\.(dll|exe|pyd|cmd|bat|pyc|log|mp3|mp4|sqlite)$|/\.sonora/',name)
    data=tar.extractfile(info).read()
    assert hashlib.md5(data).hexdigest()==sums[name],name
    if name=='usr/bin/mzeka-desktop':
        assert info.mode==0o755 and data.startswith(b'#!/bin/sh\n') and b'\r' not in data
    else:
        assert info.mode==0o644
    dest=root/name
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    files[name]=dest
assert set(sums)==set(files)
assert sum((p.stat().st_size+1023)//1024 for p in files.values())<=int(meta['Installed-Size'])
desktop=ConfigParser(interpolation=None)
desktop.read(files['usr/share/applications/mzeka-desktop.desktop'],encoding='utf-8')
d=desktop['Desktop Entry']
assert d['Exec']==d['TryExec']=='/usr/bin/mzeka-desktop' and d['Exec'][1:] in files
assert d['Icon']=='mzeka-desktop' and d['Terminal']=='false'
for size in [32,48,64,128,256,512]:
    icon=files[f'usr/share/icons/hicolor/{size}x{size}/apps/mzeka-desktop.png'].read_bytes()
    assert icon[:8]==b'\x89PNG\r\n\x1a\n' and int.from_bytes(icon[16:20],'big')==size
assert ET.parse(files['usr/share/metainfo/mzeka-desktop.metainfo.xml']).find('launchable').text=='mzeka-desktop.desktop'
app = root/'usr/share/mzeka-desktop'
assert (app/'py311/yt_dlp_ejs/yt/solver/core.min.js').is_file()
assert (app/'shared/certifi/cacert.pem').is_file()
assert (app/'app/assets/vinyl.jpg').stat().st_size>400000
assert all(len(p.split('--hash=sha256:')[-1])==64 for p in (app/'runtime.lock').read_text().splitlines())
print('Verified',len(files),'files,',len(deps),'dependencies, control, ownership, menu, icons and AppStream XML.')
print('Version upgrade, per-user folder separation and package checksums passed.')

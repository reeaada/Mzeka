"""Offline DEB packager for Mzeka Desktop. Run with Python 3.11+ and PySide6."""
from pathlib import Path, PurePosixPath
import ast
import gzip
import hashlib
import io
import os
import sys
import tarfile
import zipfile

from PySide6.QtCore import QBuffer, QIODevice, Qt
from PySide6.QtGui import QImage, QPainter

here = Path(__file__).resolve().parent
project = here.parents[1]
source = project / 'Source'
version = '0.0.23'
output = Path(sys.argv[1]).resolve() if len(sys.argv)>1 else project
out = output / f'mzeka-desktop_{version}_amd64.deb'
base = 'usr/share/mzeka-desktop/'
docs = 'usr/share/doc/mzeka-desktop/'
timestamp = int(os.environ.get('SOURCE_DATE_EPOCH','1797206400'))
payload = {}

def add(path, data, mode=0o644):
    if isinstance(data,str):
        data=data.encode('utf-8')
    if path in payload or '..' in PurePosixPath(path).parts or path.startswith('/') or '\\' in path:
        raise ValueError(path)
    if path.lower().endswith(('.exe','.dll','.pyd','.pyc','.log','.pth','.cmd')):
        raise ValueError('Unwanted file '+path)
    if path.endswith('.py'):
        target = (3,11) if '/py311/' in path else (3,10)
        ast.parse(data, path, feature_version=target)
    if b'c:\\users\\' in data.lower() or b'c:/users/' in data.lower():
        raise ValueError('Build host path in '+path)
    payload[path]=(data,mode)

def png(image):
    stream=QBuffer()
    stream.open(QIODevice.OpenModeFlag.WriteOnly)
    if not image.save(stream,'PNG'):
        raise RuntimeError('Could not export icon')
    return bytes(stream.data())

# Only the player, its fonts and its release assets. Never copy a user profile.
for part in ('main.py','app/*.py','app/assets/*.png','app/assets/vinyl.jpg','app/fonts/*.otf','app/fonts/LICENSE.txt'):
    for path in sorted(source.glob(part)):
        rel=path.relative_to(source).as_posix()
        data=path.read_bytes()
        if rel=='app/core.py':
            assert b'APP_VERSION = "v0.0.23"' in data
            data=data.replace(b'APP_VERSION = "v0.0.23"',f'APP_VERSION = "v{version}"'.encode())
        if rel.endswith('.py'):
            data=data.replace(b'\r\n',b'\n')
        add(base+rel,data)
for name in ['launch.py','setup_ui.py','runtime.lock']:
    add(base+name,(here/name).read_bytes().replace(b'\r\n',b'\n'))
add(docs+'README.Linux',(here/'README.Linux').read_bytes())
add(docs+'Guide.md',(source/'Guide.md').read_bytes().replace(b'v0.0.17',b'v0.0.23'))
add(docs+'changelog.gz',gzip.compress(b"""mzeka-desktop (0.0.23) stable; urgency=medium

  * Add uncompressed WAV downloads for individual songs and playlists.
  * Prefer lossless audio and preserve source rates, tags and cover art.

 -- 2R <mzeka@localhost.invalid>  Tue, 15 Dec 2026 00:00:00 +0000
""",mtime=0))
# Only platform-independent sources from the verified desktop dependency snapshot.
snapshot = project.parent/'Releases/Mzeka-Desktop-v0.0.17-Windows-x64.zip'
with snapshot.open('rb') as stream:
    assert hashlib.file_digest(stream,'sha256').hexdigest()=='81148a8602d792a5bf391b455480f8ceaaf97ffd40e3e695f999312f51e603fa'
prefix='Mzeka Desktop/runtime/packages/'
common={'urllib3','requests','charset_normalizer','idna','certifi'}
modern={'yt_dlp','yt_dlp_ejs','websockets'}
notices=['Mzeka Desktop 0.0.23 by 2R.','Mzeka is distributed with the following components.',
         'Inter font terms are included in /usr/share/mzeka-desktop/app/fonts/LICENSE.txt.',
         'The following third-party modules include their license notices alongside the source.']
with zipfile.ZipFile(snapshot) as z:
    for name in z.namelist():
        if not name.startswith(prefix) or name.endswith('/'):
            continue
        rel=name[len(prefix):]
        folder=rel.split('/')[0]
        key=folder.split('-')[0] if folder.endswith('.dist-info') else folder
        if key not in common|modern:
            continue
        if folder.endswith('.dist-info'):
            if '/licenses/' not in rel and not rel.endswith('/METADATA'):
                continue
            if rel.endswith('/METADATA'):
                notices.append(folder.split('.dist-info')[0]+'   '+base+('shared/' if key in common else 'py311/')+folder+'/licenses/')
        elif not rel.endswith(('.py','.js','.pem','.json','.txt','.dat')):
            continue
        add(base+('shared/' if key in common else 'py311/')+rel,z.read(name))
add(docs+'copyright','\n'.join(notices)+'\n')
icon=QImage(str(source/'app/assets/app_icon.png'))
for size in (32,48,64,128,256,512):
    img=icon.scaled(size,size,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation)
    add(f'usr/share/icons/hicolor/{size}x{size}/apps/mzeka-desktop.png',png(img))
    if size==64:
        add(base+'icon.png',png(img))
banner=QImage(560,148,QImage.Format.Format_RGB32)
painter=QPainter(banner)
painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
painter.drawImage(0,-19,QImage(str(source/'app/assets/vinyl.jpg')).scaled(560,187))
painter.drawImage(29,54,QImage(str(source/'app/assets/logo.png')).scaled(180,40))
painter.end()
add(base+'banner.png',png(banner))

add('usr/bin/mzeka-desktop','#!/bin/sh\nexec /usr/bin/python3 -I -B /usr/share/mzeka-desktop/launch.py "$@"\n',0o755)
add('usr/share/applications/mzeka-desktop.desktop',"""[Desktop Entry]
Type=Application
Name=Mzeka
GenericName=Music Player
Comment=Play music, organize playlists and follow lyrics
Exec=/usr/bin/mzeka-desktop
TryExec=/usr/bin/mzeka-desktop
Icon=mzeka-desktop
Terminal=false
Categories=AudioVideo;Audio;Player;
Keywords=Music;Audio;Playlists;Lyrics;
StartupWMClass=Mzeka
StartupNotify=false
""")
add('usr/share/metainfo/mzeka-desktop.metainfo.xml',"""<?xml version="1.0" encoding="UTF-8"?>
<component type="desktop-application">
  <id>mzeka-desktop.desktop</id>
  <metadata_license>CC0-1.0</metadata_license>
  <name>Mzeka</name>
  <summary>Play music and manage your playlists</summary>
  <description>
    <p>Listen to downloaded music offline, organize playlists and follow lyrics alongside the cover art.</p>
    <p>First launch downloads the playback components for your account. Keep an internet connection active during setup.</p>
  </description>
  <launchable type="desktop-id">mzeka-desktop.desktop</launchable>
  <releases><release version="0.0.23" date="2026-12-15"/></releases>
</component>
""")
depends = """python3 (>= 3.10), python3 (<< 3.15), python3-venv, python3-tk, python3-mutagen, python3-brotli, python3-pycryptodome,
 ca-certificates, ffmpeg, libc6 (>= 2.34), libstdc++6, libgl1, libegl1, libpulse0, libdbus-1-3, libfontconfig1, libsm6,
 libx11-xcb1, libxcb-cursor0, libxcb-xinerama0, libxkbcommon-x11-0, libxcb-icccm4, libxcb-keysyms1,
 libxcb-randr0, libxcb-shape0, libxcb-xfixes0, libxcb-image0, libxcb-render-util0, libxcb-sync1, libxcb-xkb1,
 libxcb-render0, libxcb-shm0, libxcb-util1, libxrender1, libxi6, libxext6, libice6, libxkbcommon0, libx11-6"""
def dirs(items):
    return sorted({str(d) for f in items for d in PurePosixPath(f).parents if str(d)!='.'})
control=f"""Package: mzeka-desktop
Version: {version}
Architecture: amd64
Section: sound
Priority: optional
Maintainer: 2R <mzeka@localhost.invalid>
Installed-Size: {len(dirs(payload))+sum((len(x[0])+1023)//1024 for x in payload.values())}
Depends: {depends}
Recommends: xdg-utils, libwayland-client0, libwayland-cursor0, libwayland-egl1
Description: Mzeka Desktop music player
 Play local tracks, create playlists and follow synced lyrics.
 Search online, save tracks for later and manage your downloads.
 .
 On first launch choose Set up Mzeka to fetch playback components
 for your account. Allow internet access and 1.5 GB of free space.
 Local music plays offline after this step.
""".encode('utf-8')
sums=''.join(f'{hashlib.md5(blob).hexdigest()}  {k}\n' for k,(blob,mode) in sorted(payload.items())).encode()
def make_tar(items):
    buffer=io.BytesIO()
    with tarfile.open(fileobj=buffer,mode='w',format=tarfile.GNU_FORMAT) as archive:
        for key in ['.']+dirs(items)+sorted(items):
            entry=tarfile.TarInfo('.' if key=='.' else './'+key)
            entry.uname=entry.gname='root'
            entry.mtime=timestamp
            if key not in items:
                entry.type=tarfile.DIRTYPE
                entry.mode=0o755
                archive.addfile(entry)
            else:
                content,entry.mode=items[key]
                entry.size=len(content)
                archive.addfile(entry,io.BytesIO(content))
    return gzip.compress(buffer.getvalue(),compresslevel=7,mtime=0)

manifest={'control':(control,0o644),'md5sums':(sums,0o644)}
contents=[('debian-binary',b'2.0\n'),('control.tar.gz',make_tar(manifest)),('data.tar.gz',make_tar(payload))]
with out.open('xb') as package:
    package.write(b'!<arch>\n')
    for name, blob in contents:
        header=f'{name:<16}{timestamp:<12}{0:<6}{0:<6}{"100644":<8}{len(blob):<10}\x60\n'
        assert len(header)==60
        package.write(header.encode('ascii')+blob+(b'\n' if len(blob)%2 else b''))
print(out.name, len(payload),'files',out.stat().st_size,'bytes',hashlib.sha256(out.read_bytes()).hexdigest())

"""Build one standard Windows cabinet. Its members are the MSI File keys, in sequence."""
import json
import os
import subprocess
import sys
from pathlib import Path
from PySide6.QtGui import QImage

stage = Path(sys.argv[1]).resolve()
os.chdir(stage)
player = Path('player')
paths = sorted(p for p in player.rglob('*') if p.is_file())
files = [(f'F{i:05}', p.relative_to(player).as_posix(), p.stat().st_size) for i,p in enumerate(paths, 1)]
assert ('Mzeka.exe' in {p for _,p,_ in files}) and len(files) < 32767
for name in ['vinyl.jpg','logo.png']:
    print(name, QImage(str(player/'app/assets'/name)).size(), flush=True)
Path('files.json').write_text(json.dumps(files), encoding='ascii')
directives = r'''.OPTION EXPLICIT
.Set CabinetNameTemplate=Player.cab
.Set Cabinet=ON
.Set Compress=ON
.Set CompressionType=MSZIP
.Set MaxDiskSize=0
.Set MaxCabinetSize=0
.Set DiskDirectoryTemplate=.
.Set MaxDiskFileCount=0
.Set FolderSizeThreshold=33554432
.Set RptFileName=Player.rpt
.Set InfFileName=Player.inf
'''
for filekey, name, size in files:
    directives += f'"{player / name}" {filekey}\n'
Path('Player.ddf').write_text(directives, encoding='ascii')
result = subprocess.run([str(Path(os.environ['WINDIR'])/'System32/makecab.exe'), '/V1','/F','Player.ddf'],
                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
if result.returncode or not Path('Player.cab').is_file():
    print(result.stdout[-900:])
    raise SystemExit(1)
print(Path('Player.rpt').read_text(encoding='ascii',errors='replace')[:500])

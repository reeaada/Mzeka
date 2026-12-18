"""Stage the tested player without bundling the portable launcher's first-run cache."""
import hashlib
import struct
import sys
from pathlib import Path
from zipfile import ZipFile

from PySide6.QtCore import QBuffer, QIODevice, Qt
from PySide6.QtGui import QImage

stage = Path(sys.argv[1]).resolve()
player = stage / 'player'
player.mkdir()
with ZipFile(stage / 'Player.zip') as z:
    for member in z.infolist():
        path = (player / member.filename).resolve()
        if not path.is_relative_to(player) or ':' in member.filename or member.is_dir():
            raise ValueError(member.filename)
        path.parent.mkdir(exist_ok=True, parents=True)
        data = z.read(member)
        if member.filename in ('app/core.py', 'Guide.md', 'Licenses/Components.txt', 'check_player.py'):
            data = data.replace(b'v0.0.18', b'v0.0.23')
        with path.open('xb') as out:
            out.write(data)
source=Path(__file__).resolve().parents[2]/'Source'
for pattern in ('app/*.py','main.py','Guide.md'):
    for item in source.glob(pattern):
        (player/item.relative_to(source)).write_bytes(item.read_bytes())
if b'APP_VERSION = "v0.0.23"' not in (player / 'app/core.py').read_bytes():
    raise RuntimeError('Missing version label')
logo = QImage(str(player / 'app/assets/app_icon.png'))
sizes = (16, 24, 32, 48, 64, 128, 256)
entries = bytearray(struct.pack('<HHH', 0, 1, len(sizes)))
images = bytearray()
for size in sizes:
    buffer = QBuffer()
    buffer.open(QIODevice.WriteOnly)
    if not logo.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation).save(buffer, 'PNG'):
        raise ValueError('Could not encode icon')
    image = bytes(buffer.data())
    offset = 6 + 16 * len(sizes) + len(images)
    entries += struct.pack('<BBBBHHII', size % 256, size % 256, 0, 0, 1, 32, len(image), offset)
    images += image
(stage / 'Mzeka.ico').write_bytes(entries + images)
print('Prepared player and Mzeka icon.')

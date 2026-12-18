"""Validate the actual Debian artifact and unpack it for the desktop smoke test."""
import hashlib,io,tarfile,sys
from pathlib import Path
with Path(sys.argv[1]).open('rb') as f:
    assert f.read(8)==b'!<arch>\n'
    members={}
    while header:=f.read(60):
        size=int(header[48:58])
        members[header[:16].strip().decode()]=f.read(size)
        f.read(size%2)
assert members['debian-binary']==b'2.0\n'
with tarfile.open(fileobj=io.BytesIO(members['control.tar.gz'])) as control:
    meta=control.extractfile('./control').read()
    assert b'Version: 0.0.23' in meta and b'Architecture: amd64' in meta
    md5sums=control.extractfile('./md5sums').read().decode().splitlines()
with tarfile.open(fileobj=io.BytesIO(members['data.tar.gz'])) as data:
    for row in md5sums:
        checksum,path=row.split('  ',1)
        assert hashlib.md5(data.extractfile('./'+path).read()).hexdigest()==checksum
    data.extractall(sys.argv[2],filter='data')
print('Verified all',len(md5sums),'files.')

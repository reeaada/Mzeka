"""Read the final MSI, expand its cabinet and verify every file and target with Windows APIs."""
import ctypes as c
import hashlib
import os
from pathlib import Path
import subprocess
import sys
from verify_plan import api, handle, ok, ptr, root

db = handle()
ok(api.MsiOpenDatabaseW(str(root/'Mzeka.msi'),None,ptr(db)))
def rows(query):
    view = handle()
    ok(api.MsiDatabaseOpenViewW(db, query, ptr(view)))
    ok(api.MsiViewExecute(view, 0))
    rec = handle()
    while True:
        rc = api.MsiViewFetch(view,ptr(rec))
        if rc == 259:
            break
        ok(rc)
        yield rec
        api.MsiCloseHandle(rec)
    api.MsiCloseHandle(view)


def field(record,i):
    text = c.create_unicode_buffer(1024)
    size = handle(1024)
    ok(api.MsiRecordGetStringW(record,i,text,ptr(size)))
    return text.value


def sha(p):
    with p.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').digest()


def read_table(name,*columns):
    query = "SELECT " + ','.join('\x60'+n+'\x60' for n in columns) + " FROM \x60"+name+"\x60"
    return [[field(row,i+1) for i in range(len(columns))] for row in rows(query)]


def output_path(folder):
    if folder=='INSTALLDIR':
        return destination
    parent,name = dirs[folder]
    assert parent and folder not in ('TARGETDIR','LocalAppDataFolder','ProgramMenuFolder','DesktopFolder')
    return output_path(parent) / name.split('|')[-1]


out = root/'Verification'
out.mkdir()
destination = out/'Programs/Mzeka'
cab = out/'payload.cab'
for record in rows("SELECT \x60Data\x60 FROM \x60_Streams\x60 WHERE \x60Name\x60 = 'Player.cab'"):
    with cab.open('xb') as stream:
        buf=c.create_string_buffer(1024*1024)
        while True:
            n=handle(len(buf))
            ok(api.MsiRecordReadStream(record,1,buf,ptr(n)))
            stream.write(buf.raw[:n.value])
            if n.value == 0:
                break
assert sha(cab)==sha(root/'Player.cab')
raw = out/'members'
raw.mkdir()
subprocess.run([str(Path(os.environ['WINDIR'])/'System32/expand.exe'),str(cab),'-F:*',str(raw)],
               stdout=subprocess.DEVNULL,check=True)
dirs = {k:(v,n) for k,v,n in read_table('Directory','Directory','Directory_Parent','DefaultDir')}
owners = dict(read_table('Component','Component','Directory_'))
sources = read_table('File','File','Component_','FileName','FileSize')
assert len(sources)==len(list(raw.iterdir()))==len([p for p in (root/'player').rglob('*') if p.is_file()])
for key,comp,name,size in sources:
    dest = output_path(owners[comp])/name.split('|')[-1]
    src = raw/key
    assert dest.resolve().is_relative_to(destination.resolve())
    assert not dest.exists() and src.stat().st_size == int(size)
    assert sha(src)==sha(root/'player'/dest.relative_to(destination)),name
    dest.parent.mkdir(exist_ok=True,parents=True)
    src.rename(dest)
print('Verified',len(sources),'installed file hashes and paths.',flush=True)
reg = read_table('Registry','Root','Key')
assert all(hive=='1' and key.startswith('Software\\2R\\Mzeka Desktop') for hive,key in reg)
seq = {a for a, in read_table('InstallExecuteSequence','Action')}
assert {'RemoveFiles','RemoveShortcuts','RemoveRegistryValues','RegisterProduct','PublishProduct'} <= seq
links = read_table('Shortcut','Directory_','Target')
assert {d for d,_ in links}=={'DesktopFolder','ProgramMenuFolder'}
assert all([file,comp,n,sz] in sources and n=='Mzeka.exe' for file,comp,n,sz in sources if file==links[0][1][2:-1])
assert {target for _,target in links}=={'[#'+next(key for key,_,n,_ in sources if n=='Mzeka.exe')+']'}
api.MsiCloseHandle(db)
env = dict(os.environ, PATH=os.environ['WINDIR']+'\\System32;'+os.environ['WINDIR'],PYTHONHOME='Z:\\missing')
subprocess.run([str(destination/'Mzeka.exe'),'--self-test'],env=env,cwd=out,check=True,timeout=80)
print('Passed Mzeka startup from the MSI payload with an isolated, offline profile.')

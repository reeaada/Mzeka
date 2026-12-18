"""Author an x64 per-user Windows Installer package using only built-in MSI APIs."""
import ctypes as c
import json
import os
import re
import sys
import uuid
from pathlib import Path, PurePosixPath

stage = Path(sys.argv[1]).resolve()
os.chdir(stage)
version = '0.0.23'
product = '{0C6A1A42-7C77-44D6-95D9-AAC39A002CAD}'
upgrade = '{232278CE-7D29-4BE9-B7CC-B76916C3EA79}'
msi = c.WinDLL('msi')
handle = c.c_uint
out = c.byref
files = json.loads(Path('files.json').read_text(encoding='ascii'))
assert len(files) > 1500 and Path('Player.cab').is_file()


def check(status, what):
    if status:
        raise RuntimeError(f'{what} returned MSI error {status}: {c.FormatError(status)}')


def guid(key):
    return '{' + str(uuid.uuid5(uuid.UUID(upgrade),key.lower())).upper() + '}'


def table(name, columns, types, primary, rows):
    headings = columns.split()
    types = types.split()
    assert len(types) == len(headings)
    body = [headings, types, [name] + primary.split()]
    for r in rows:
        assert len(r) == len(headings), (name, r)
        body.append([str(x) if x is not None else '' for x in r])
    path = Path(name + '.idt')
    path.write_bytes((''.join('\t'.join(row) + '\r\n' for row in body)).encode('ascii'))
    check(msi.MsiDatabaseImportW(db, str(stage), path.name), 'Import ' + name)


def embed(name, col, key, path):
    view = handle()
    sql = f'INSERT INTO \x60{name}\x60 (\x60{col}\x60, \x60Data\x60) VALUES (?, ?)'
    check(msi.MsiDatabaseOpenViewW(db, sql, out(view)), 'Open ' + name)
    record = msi.MsiCreateRecord(2)
    check(msi.MsiRecordSetStringW(record, 1, key), key)
    check(msi.MsiRecordSetStreamW(record, 2, str(stage/path)), path)
    check(msi.MsiViewExecute(view, record), 'Embed ' + path)
    msi.MsiCloseHandle(record)
    msi.MsiCloseHandle(view)


def filename(name, index, prefix):
    if re.fullmatch(r'[a-zA-Z0-9_-]{1,8}(\.[a-zA-Z0-9_-]{1,3})?', name):
        return name
    suffix = PurePosixPath(name).suffix[:4].upper()
    return f'{prefix}{index:07}{suffix}|{name}'


def fileversion(path):
    if path.suffix.lower() not in ('.exe', '.dll', '.pyd'):
        return ''
    buf = c.create_unicode_buffer(96)
    length = handle(len(buf))
    if msi.MsiGetFileVersionW(str(path), buf, out(length), None, None) == 0:
        return buf.value
    return ''


db = handle()
if Path('Mzeka.msi').exists():
    raise FileExistsError('Use an empty staging directory.')
check(msi.MsiOpenDatabaseW(str(stage/'Mzeka.msi'), c.c_void_p(3), out(db)), 'Create MSI')
summary = handle()
check(msi.MsiGetSummaryInformationW(db, None, 16, out(summary)), 'Summary')
for field, value in {
    1:1252, 2:'Installation Database', 3:'Mzeka Desktop', 4:'2R', 5:'Music, Mzeka, Installer',
    6:'Mzeka Desktop for Windows x64', 7:'x64;1033', 9:'{'+str(uuid.uuid4()).upper()+'}',
    14:500, 15:10, 18:'Mzeka Desktop Tools', 19:2
}.items():
    vt = (2 if field == 1 else 3) if isinstance(value,int) else 30
    check(msi.MsiSummaryInfoSetPropertyW(summary, field, vt, value if vt != 30 else 0, None,
                                         value if vt == 30 else None), f'Summary property {field}')
check(msi.MsiSummaryInfoPersist(summary), 'Persist summary')
msi.MsiCloseHandle(summary)

# ALLUSERS absent and summary word count 10 select a compressed per-user install.
table('Property','Property Value','s72 l0','Property',{
    'ProductCode':product, 'UpgradeCode':upgrade, 'ProductName':'Mzeka Desktop',
    'ProductVersion':version, 'Manufacturer':'2R', 'ProductLanguage':'1033',
    'ARPPRODUCTICON':'Mzeka.ico','ARPNOMODIFY':'1','ARPNOREPAIR':'1',
    'INSTALLLEVEL':'1','SecureCustomProperties':'MZEKAOLDER;MZEKANEWER',
    'DiskPrompt':'Mzeka Desktop Setup','DefaultUIFont':'DlgFont8'
}.items())
table('Upgrade','UpgradeCode VersionMin VersionMax Language Attributes Remove ActionProperty',
      's38 S20 S20 S255 i4 S255 s72','UpgradeCode VersionMin VersionMax Language Attributes',[
    [upgrade,'',version,'',0,'','MZEKAOLDER'],[upgrade,version,'','',2,'','MZEKANEWER']])
table('LaunchCondition','Condition Description','s255 l255','Condition',[
    ['Installed OR (VersionNT64 AND NOT ALLUSERS)','Install Mzeka for your account on a 64-bit Windows PC.'],
    ['Installed OR NOT MZEKANEWER','A newer version of Mzeka is already installed.']])
directories = [
    ('TARGETDIR','','SourceDir'), ('LocalAppDataFolder','TARGETDIR','.'),
    ('UserPrograms','LocalAppDataFolder','Programs'),('INSTALLDIR','UserPrograms','Mzeka'),
    ('ProgramMenuFolder','TARGETDIR','.'), ('DesktopFolder','TARGETDIR','.')]
directory_ids = {'.':'INSTALLDIR'}
def directory(path):
    key = str(path)
    if key not in directory_ids:
        parent = directory(path.parent)
        number = len(directory_ids)
        directory_ids[key] = f'D{number:04}'
        directories.append((directory_ids[key],parent,filename(path.name,number,'D')))
    return directory_ids[key]

components, mappings, file_rows, keys, links = [], [], [], [], []
by_folder = {}
for i, (fileid, name, size) in enumerate(files, 1):
    path = PurePosixPath(name)
    folder = directory(path.parent)
    comp = 'C' + folder
    if folder not in by_folder:
        # One ownership marker per application folder under the installing user's registry.
        by_folder[folder] = comp
        key = 'K' + folder
        components.append((comp,guid('dir/'+str(path.parent)),folder,260,'',key))
        mappings.append(('Player',comp))
        keys.append((key,1,r'Software\2R\Mzeka Desktop\Components',folder,version,comp))
    if name == 'Mzeka.exe':
        launcher = fileid
    file_rows.append((fileid,comp,filename(path.name,i,'M'),size,fileversion(stage/'player'/path),'',512,i))

for id_, location, feature in [('Start','ProgramMenuFolder','Player'),('Desktop','DesktopFolder','Desktop')]:
    comp = 'Link' + id_
    components.append((comp,guid(comp),'INSTALLDIR',260,'','K'+id_))
    keys.append(('K'+id_,1,r'Software\2R\Mzeka Desktop',id_,version,comp))
    mappings.append((feature,comp))
    links.append((comp,location,'Mzeka',comp,'[#'+launcher+']','','Mzeka Desktop','','','',1,'INSTALLDIR','','','',''))
table('Directory','Directory Directory_Parent DefaultDir','s72 S72 l255','Directory',directories)
table('Feature','Feature Feature_Parent Title Description Display Level Directory_ Attributes',
      's38 S38 L64 L255 I2 i2 S72 i2','Feature',[
    ['Player','','Mzeka Desktop','Player and Start menu shortcut',1,1,'INSTALLDIR',8],
    ['Desktop','','Desktop shortcut','Launch Mzeka from your desktop',2,2,'',8]])
table('Component','Component ComponentId Directory_ Attributes Condition KeyPath','s72 S38 s72 i2 S255 S72','Component',components)
table('FeatureComponents','Feature_ Component_','s38 s72','Feature_ Component_',mappings)
table('Registry','Registry Root Key Name Value Component_','s72 i2 l255 L255 L0 s72','Registry',keys)
table('File','File Component_ FileName FileSize Version Language Attributes Sequence',
      's72 s72 l255 i4 S72 S20 I2 i2','File',file_rows)
table('Shortcut','Shortcut Directory_ Name Component_ Target Arguments Description Hotkey Icon_ IconIndex ShowCmd WkDir DisplayResourceDLL DisplayResourceId DescriptionResourceDLL DescriptionResourceId',
      's72 s72 l128 s72 s72 S255 L255 I2 S72 I2 I2 S72 S255 I2 S255 I2','Shortcut',links)
table('Media','DiskId LastSequence DiskPrompt Cabinet VolumeLabel Source','i2 i4 L64 S255 S32 S72','DiskId',
      [[1,len(files),'','#Player.cab','','']])
table('Icon','Name Data','s72 v0','Name',[])
embed('Icon','Name','Mzeka.ico','Mzeka.ico')
embed('_Streams','Name','Player.cab','Player.cab')

def sequence(name, actions):
    table(name,'Action Condition Sequence','s72 S255 I2','Action',
          [(act,cond,seq) for seq,act,cond in actions])

cost = [(800,'CostInitialize',''), (900,'FileCost',''), (1000,'CostFinalize','')]
detect = [(25,'FindRelatedProducts','NOT Installed'), (100,'LaunchConditions','')]
begin = [(1400,'InstallValidate',''), (1500,'InstallInitialize','')]
finish = [(6600,'InstallFinalize','')]
sequence('InstallUISequence',detect+cost+[(1300,'ExecuteAction','')])
sequence('InstallExecuteSequence',detect+cost+begin+[
    (1510,'RemoveExistingProducts','MZEKAOLDER'),(1600,'ProcessComponents',''),
    (1800,'UnpublishFeatures',''),(2600,'RemoveRegistryValues',''),(3200,'RemoveShortcuts',''),
    (3500,'RemoveFiles',''),(3600,'RemoveFolders',''),(3700,'CreateFolders',''),
    (4000,'InstallFiles',''),(4500,'CreateShortcuts',''),(5000,'WriteRegistryValues',''),
    (6100,'RegisterUser',''),(6200,'RegisterProduct',''),(6300,'PublishFeatures',''),
    (6400,'PublishProduct','')]+finish)
sequence('AdminUISequence',cost+[(1300,'ExecuteAction','')])
sequence('AdminExecuteSequence',cost+begin+[(3900,'InstallAdminPackage',''),(4000,'InstallFiles','')]+finish)
table('ActionText','Action Description Template','s72 L64 L128','Action',[
    ['InstallFiles','Installing Mzeka Desktop','[1]'],
    ['RemoveFiles','Removing application files','[1]'],
    ['CreateShortcuts','Creating shortcuts','[1]'],
    ['RemoveShortcuts','Removing shortcuts','[1]'],
    ['RegisterProduct','Registering Mzeka with Windows',''],
    ['InstallFinalize','Finishing setup','']])
check(msi.MsiDatabaseCommit(db), 'Commit MSI')
msi.MsiCloseHandle(db)
print(len(files), 'files in',len(components),'components. MSI size',Path('Mzeka.msi').stat().st_size)

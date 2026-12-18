"""Read, fill and persist music metadata without dropping unrelated fields."""
import base64
import hashlib
import os
import re
import shutil
import tempfile
import urllib.request
from pathlib import Path

import mutagen
from mutagen import id3
from mutagen.flac import Picture, FLAC
from mutagen.mp4 import MP4, MP4Cover, MP4FreeForm
from PySide6.QtCore import QBuffer, QIODevice, Qt
from PySide6.QtGui import QImage

NOISE = re.compile(r"(?i)\s*[\[(](?:[^\])]*(?:official|officiel|music video|lyric video|visuali[sz]er|video clip)[^\])]*|(?:full )?(?:hd|hq|4k|1080p|lyrics?|audio|clip|video))[\])]")
FIELDS = {'title':('TIT2','©nam'), 'artist':('TPE1','©ART'), 'album':('TALB','©alb'), 'date':('TDRC','©day')}
SOURCE = '----:com.apple.iTunes:MZEKA_ID'

def clean(title, artist=''):
    title = NOISE.sub('', str(title or ''))
    title = re.sub(r'(?i)\s*[|/-]\s*(?:official (?:music )?video|official audio|hd|4k|lyrics?)\s*$', '', title)
    title = ' '.join(title.split()).strip(' -–')
    pair = re.split(r'\s+[-–—]\s+',title,maxsplit=1)
    if len(pair)==2 and all(pair):
        guessed,title = pair
        artist = artist or guessed
    return title, re.sub(r'(?i)\s*-\s*topic$|vevo$', '', str(artist or '')).strip()

def first(value):
    if isinstance(value, (list,tuple)):
        value = value[0] if value else ''
    return str(value or '').strip()

def read(audio):
    tags=audio.tags or {}
    return {k:first(tags.get(frame if isinstance(tags,id3.ID3) else atom if isinstance(audio,MP4) else k))
            for k,(frame,atom) in FIELDS.items()}

def art(audio):
    tags=audio.tags or {}
    if getattr(audio,'pictures',None):
        return audio.pictures[0].data
    if hasattr(tags,'getall') and tags.getall('APIC'):
        return tags.getall('APIC')[0].data
    if tags.get('covr'):
        return bytes(tags['covr'][0])
    if tags.get('metadata_block_picture'):
        return Picture(base64.b64decode(tags['metadata_block_picture'][0])).data
    if tags.get('coverart'):
        return base64.b64decode(tags['coverart'][0])

def jpeg(data):
    if not data or len(data)>24*1024*1024:
        return None
    img=QImage.fromData(data)
    if img.isNull():
        return None
    if max(img.width(),img.height())>1200:
        img=img.scaled(1200,1200,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation)
    buf=QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    return bytes(buf.data()) if img.save(buf,'JPEG',92) else None

def get_art(url):
    if not url or not str(url).startswith('https://'):
        return None
    try:
        with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0'}),timeout=5) as res:
            return jpeg(res.read(12*1024*1024))
    except Exception:
        return None

def folder_art(p):
    for stem in (p.stem,'cover','folder','front','Cover','Folder'):
        for ext in ('.jpg','.png','.jpeg','.webp'):
            image=p.parent/(stem+ext)
            try:
                if image.is_file() and image.stat().st_size<12*1024*1024:
                    data=jpeg(image.read_bytes())
                    if data:
                        return data
            except OSError:
                continue

def write(p, fields, picture=None, key=None):
    audio=mutagen.File(p)
    if audio is None:
        raise ValueError('Unreadable media')
    if audio.tags is None:
        audio.add_tags()
    tags=audio.tags
    for k,value in fields.items():
        if not value:
            continue
        frame,atom=FIELDS[k]
        if isinstance(tags,id3.ID3):
            tags.setall(frame,[getattr(id3,frame)(encoding=3,text=[str(value)])])
        elif isinstance(audio,MP4):
            tags[atom]=[str(value)]
        else:
            tags[k]=[str(value)]
    if key:
        if isinstance(tags,id3.ID3):
            tags.add(id3.TXXX(encoding=3,desc='MZEKA_ID',text=[key]))
        elif isinstance(audio,MP4):
            tags[SOURCE]=[MP4FreeForm(key.encode())]
    if picture:
        if isinstance(tags,id3.ID3):
            tags.add(id3.APIC(encoding=3,mime='image/jpeg',type=3,desc='Mzeka',data=picture))
        elif isinstance(audio,MP4):
            tags['covr']=[MP4Cover(picture,imageformat=MP4Cover.FORMAT_JPEG)]
        else:
            pic=Picture()
            pic.type,pic.mime,pic.data=3,'image/jpeg',picture
            image=QImage.fromData(picture)
            pic.width,pic.height,pic.depth=image.width(),image.height(),24
            if isinstance(audio,FLAC):
                audio.add_picture(pic)
            else:
                tags['metadata_block_picture']=[base64.b64encode(pic.write()).decode('ascii')]
    audio.save()

def tag_download(source, info, track, key, cached):
    raw=info.get('track') or getattr(track,'title',None) or info.get('title') or key
    title,artist=clean(raw,info.get('artist') or info.get('album_artist'))
    if not artist:
        _,artist=clean(info.get('title') or raw)
    artist=artist or clean('',getattr(track,'channel','') or info.get('uploader') or info.get('channel'))[1]
    year=str(info.get('release_year') or info.get('release_date') or info.get('upload_date') or '')[:4]
    existing=read(mutagen.File(source))
    fields={'title':title or existing['title'] or key,'artist':artist or existing['artist'] or 'Unknown artist',
            'album':info.get('album') or existing['album'] or title,'date':year if year.isdigit() else existing['date']}
    picture=None
    if cached and cached.is_file():
        try:
            data=cached.read_bytes()
            if QImage.fromData(data).width()>=640:
                picture=jpeg(data)
        except OSError:
            pass
    if not picture:
        picture=get_art(info.get('thumbnail') or getattr(track,'art_url',''))
    if not picture and cached and cached.is_file():
        try:
            picture=jpeg(cached.read_bytes())
        except OSError:
            pass
    if not picture:
        picture=jpeg(getattr(track,'thumb',None))
    write(source,fields,picture,key)
    return fields

def import_file(original, target, update):
    """Change only a staged copy. Publish once Mutagen has successfully reopened it."""
    data=mutagen.File(original)
    if data is None:
        raise ValueError('Unsupported audio file')
    fields=read(data)
    title,artist=clean(fields['title'] or original.stem,fields['artist'])
    _,guess=clean(original.stem)
    year=re.search(r'(?<!\d)(?:19|20)\d{2}(?!\d)',original.parent.name+' '+original.stem)
    values={'title':title or original.stem,'artist':artist or guess or 'Unknown artist',
            'album':fields['album'] or original.parent.name,'date':fields['date'] or (year[0] if year else '')}
    changes={k:v for k,v in values.items() if v and v!=fields[k]}
    picture=None if art(data) else folder_art(original)
    if not update and target==original:
        return picture
    if target==original and not changes and not picture:
        return None
    before=original.stat()
    with tempfile.TemporaryDirectory(dir=target.parent,prefix='.mzeka-') as folder:
        temp=Path(folder)/('song'+target.suffix)
        shutil.copy2(original,temp)
        if changes or picture:
            write(temp,changes,picture)
            if mutagen.File(temp) is None:
                raise ValueError('Could not verify tags')
        if target==original:
            now=original.stat()
            if (now.st_size,now.st_mtime_ns)!=(before.st_size,before.st_mtime_ns) or now.st_nlink>1:
                raise OSError('File changed or has multiple links')
            os.replace(temp,target)
        else:
            from .core import _publish_file
            _publish_file(temp,target)
    return picture

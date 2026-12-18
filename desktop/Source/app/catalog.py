"""Persistent library preferences, background discovery and per-list sorting."""
import hashlib
import json
import math
import os
import re
import subprocess
import time
from pathlib import Path
from PySide6.QtCore import QThread, Signal
from . import metadata

LIKED='Liked Songs'
SORTS=[('title','Title A–Z'),('reverse','Title Z–A'),('artist','Artist'),
       ('new','Date added · newest'),('old','Date added · oldest'),
       ('short','Duration · shortest'),('long','Duration · longest'),
       ('plays','Most played'),('recent','Recently played')]

def load(path):
    try:
        data=json.loads(path.read_text(encoding='utf-8'))
        return data if isinstance(data,dict) else {}
    except (OSError,ValueError):
        return {}

def save(path,data):
    path.parent.mkdir(exist_ok=True,parents=True)
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data,ensure_ascii=False),encoding='utf-8')
    tmp.replace(path)

def stamp(path):
    st=path.stat()
    return [st.st_size,st.st_mtime_ns]

def digest(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for block in iter(lambda:f.read(512*1024),b''):
            h.update(block)
    return h.hexdigest()

class Scan(QThread):
    progress=Signal(str)
    result=Signal(object,object)
    def __init__(self, lib, roots):
        super().__init__()
        self.roots=roots
        self.rows=dict(lib.catalog.get('imports',{}))
        self.excluded=set(lib.catalog.get('excluded',[]))
        self.managed=list(lib.tracks)

    def run(self):
        from .core import LIBRARY_DIR,FALLBACK_DIR,cover_path,cache_embedded_cover
        managed={LIBRARY_DIR,FALLBACK_DIR}
        seen=set()
        for entry in self.rows.values():
            try:
                if entry.get('hash') and Path(entry['path']).is_file():
                    seen.add(entry['hash'])
            except OSError:
                pass
        kept={}
        failures=[]
        for p in self.managed:
            if p.parent in managed and p.exists():
                try:
                    seen.add(digest(p))
                except OSError:
                    pass
        n=0
        for directory,options in self.roots.items():
            root=Path(directory)
            if not root.is_dir():
                kept.update({k:v for k,v in self.rows.items() if v.get('root')==directory})
                failures.append('Folder unavailable: '+root.name)
                continue
            for parent,folders,names in os.walk(root):
                folders[:]=sorted(d for d in folders if not d.startswith('.') and not (Path(parent)/d).is_symlink())
                if Path(parent) in managed:
                    continue
                for name in sorted(names):
                    if self.isInterruptionRequested():
                        return
                    src=Path(parent)/name
                    if src.suffix.lower() not in {'.mp3','.m4a','.wav','.flac','.ogg'} or src.is_symlink():
                        continue
                    k=str(src)
                    if k in self.excluded or k in kept:
                        continue
                    try:
                        if not src.is_file():
                            continue
                        old=self.rows.get(k,{})
                        p=Path(old.get('path',k))
                        copying=options['copy']
                        if (old.get('stamp')==stamp(src) and p.is_file() and copying==(p!=src)
                                and (old.get('tagged') or not options['update'])):
                            kept[k]=old
                            seen.add(old.get('hash'))
                            continue
                        n+=1
                        if n==1 or n%10==0:
                            self.progress.emit(f'Scanning · {n}')
                        sig=digest(src)
                        if sig in seen and old.get('hash')!=sig:
                            continue
                        p=src
                        if copying:
                            p=LIBRARY_DIR/name
                            count=1
                            while p.exists():
                                count+=1
                                p=LIBRARY_DIR/f'{src.stem} ({count}){src.suffix}'
                        try:
                            image=metadata.import_file(src,p,options['update'])
                        except Exception as exc:
                            failures.append(f'{src.name}: {str(exc)[:80]}')
                            if copying or not metadata.mutagen.File(src):
                                continue
                            image=None
                        if not cache_embedded_cover(p) and image:
                            target=cover_path(p)
                            target.parent.mkdir(parents=True,exist_ok=True)
                            target.write_bytes(image)
                        seen.add(sig)
                        kept[k]=dict(path=str(p),stamp=stamp(src),root=directory,hash=sig,tagged=options['update'])
                    except Exception as exc:
                        failures.append(f'{src.name}: {str(exc)[:80]}')
        self.result.emit(kept,failures)

def analyze(exe,path):
    command=[exe,'-nostdin','-hide_banner','-nostats','-i',str(path),'-map','0:a:0','-vn',
             '-af','loudnorm=I=-14:TP=-1:LRA=11:print_format=json','-f','null','-']
    data=subprocess.run(command,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=300,
                        creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0) | getattr(subprocess,'BELOW_NORMAL_PRIORITY_CLASS',0),check=True).stderr
    stats=json.loads(data[data.rfind(b'{'):data.rfind(b'}')+1])
    loud,peak=float(stats['input_i']),float(stats['input_tp'])
    if not math.isfinite(loud+peak):
        return 0.
    return round(min(18.,-14-loud,-1-peak),3)

class Analyzer(QThread):
    found=Signal(object,object,float)
    def __init__(self,paths):
        super().__init__()
        from threading import Event
        self.paths=paths
        self.busy=Event()
    def run(self):
        from .core import ffmpeg_exe
        for path in self.paths:
            while self.busy.is_set() and not self.isInterruptionRequested():
                self.msleep(150)
            if self.isInterruptionRequested():
                return
            try:
                version=stamp(path)
                self.found.emit(path,version,analyze(ffmpeg_exe(),path))
            except (ValueError,OSError,KeyError,subprocess.SubprocessError):
                continue

def sort_items(win,items,key,grid=False,playlist=False):
    lib=win.library
    stats=lib.catalog.setdefault('stats',{})
    if key in ('manual','added',None):
        return list(items)
    if key in ('new','old') and playlist:
        from .core import track_entry,_ident
        order=win.playlists.prefs.get(win.lists.current,{}).get('order',{})
        return sorted(items,key=lambda t:order.get(_ident(track_entry(t)),0),reverse=key=='new')
    if key in ('new','old') and grid:
        order=lib.catalog.get('created',{})
        return sorted(items,key=lambda n:order.get(n,0),reverse=key=='new')
    def metric(item):
        if grid and key in ('title','reverse'):
            return item.casefold()
        if grid and key in ('plays','recent'):
            return lib.catalog.get('playlist_stats',{}).get(item,{}).get(key,0)
        tracks=win.playlists.tracks(item) if grid else [item]
        if key in ('new','old'):
            return lib.catalog['added'].get(str(item),0)
        if key in ('short','long'):
            return sum(lib.known_duration(t) or 0 for t in tracks)
        if key in ('title','reverse','artist'):
            return min((lib.fast_names(t)[int(key=='artist')].casefold() for t in tracks),default='')
        numbers=[stats.get(str(t),{}).get(key,0) for t in tracks]
        return sum(numbers)
    return sorted(items,key=metric,reverse=key in ('reverse','long','new','plays','recent'))

def record(lib,key,playlist=False):
    info=lib.catalog.setdefault('playlist_stats' if playlist else 'stats',{}).setdefault(str(key),{})
    info.update(plays=info.get('plays',0)+1,recent=time.time())
    lib.save_later()

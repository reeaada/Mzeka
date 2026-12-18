"""Core logic (no widgets): library, playlists, playback engine, covers, YouTube workers."""
import hashlib
from collections import deque
from threading import Lock

from .transfers import Meter, Status, TRACK_LIMIT, media_client, size_text
import json
import os
import random
import re
import shutil
import stat
import sys
import tempfile
import time
import unicodedata
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QStandardPaths, QBuffer, QFile, QIODevice, QSaveFile, QObject, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QImage, QImageReader
from PySide6.QtMultimedia import QAudioOutput, QMediaDevices, QMediaPlayer
from . import metadata, catalog, export_media
try:
    import mutagen  # song length / artist tags / YouTube id of old downloads
except ImportError:
    mutagen = None

# ---- Settings you may want to change -----------------------------------------------
APP_NAME = "Mzeka"
APP_VERSION = "v0.0.23"
# The folders keep their old names on purpose so your existing songs and playlists carry over.
DATA_DIR = Path.home() / ".sonora"                 # playlists, covers, lyrics, bundled ffmpeg


def music_folder():
    """Keep a pre-existing library, including a library copied over from Windows."""
    previous = Path.home() / "Music" / "Sonora"
    if sys.platform.startswith("linux") and not previous.is_dir():
        location = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.MusicLocation)
        if location and Path(location).is_absolute() and Path(location) != Path.home():
            return Path(location) / "Sonora"
    return previous


LIBRARY_DIR = music_folder()
TRASH = "Recycle Bin" if os.name == "nt" else "Trash"
TOOLS_DIR = Path(__file__).resolve().parent / "runtime"
FALLBACK_DIR = DATA_DIR / "downloads"
AUDIO_EXTS = {".mp3", ".m4a", ".mp4", ".wav", ".flac", ".ogg", ".opus"}
SEARCH_LIMIT = 20

COVER_DIR = DATA_DIR / "covers"
LYRICS_DIR = DATA_DIR / "lyrics"
PLAYLIST_COVER_DIR = DATA_DIR / "playlist_covers"   # custom playlist pictures
STREAM_DIR = DATA_DIR / "stream_cache"             # temporary audio for streamed songs
STREAM_KEEP_DAYS = 3
_TEMP_NAME = re.compile(r"(\.f\d+|\.temp)$")       # yt-dlp half-finished files
_UA = {"User-Agent": "Mozilla/5.0"}


def fmt_secs(seconds):
    s = int(seconds or 0)
    h, rem = divmod(s, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def js_runtimes():
    bundled = TOOLS_DIR / ("node.exe" if os.name == "nt" else "node")
    if bundled.is_file():
        return {"node": {"path": str(bundled)}}
    for name in ("node", "deno"):
        binary = shutil.which(name)
        if binary:
            return {name: {"path": binary}}
    return {}


def ydl_options():
    return {"quiet": True, "no_warnings": True, "noprogress": True,
            "noplaylist": True, "js_runtimes": js_runtimes(), "socket_timeout": 20,
            "retries": 3, "fragment_retries": 3, "extractor_retries": 2}


class StreamTrack:
    """A song played straight from YouTube (nothing is saved to the library).

    `id` is the YouTube video id. Imported Spotify songs have no id yet: they carry a
    search `query` and get matched on YouTube the first time they are played."""
    suffix = ".youtube"

    def __init__(self, id=None, title="", channel="", duration=None, query=None, key=None, url="", art_url=""):
        self.url, self.art_url = url, art_url
        if url:
            self.suffix = ".soundcloud"
        self.id, self.title, self.channel, self.duration = id, title, channel, duration
        self.thumb = None            # small thumbnail bytes from the search result (for the cover)
        self.query = query or f"{channel} {title}".strip()
        self.key = key or id

    @property
    def stem(self):
        return self.title

    @property
    def name(self):
        return self.key

    def __str__(self):
        return f"yt:{self.key}"

    def __eq__(self, other):
        return isinstance(other, StreamTrack) and other.key == self.key

    def __hash__(self):
        return hash(("yt", self.key))


def track_key(track):
    """Stable short id for a song (used for cover / lyrics cache files)."""
    if isinstance(track, StreamTrack):
        return "yt_" + hashlib.md5(str(track.key).encode("utf-8")).hexdigest()[:16]
    path=Path(track)
    name=path.stem if path.parent in (LIBRARY_DIR,FALLBACK_DIR) else str(path)
    return hashlib.md5(name.encode("utf-8")).hexdigest()[:16]


def cover_path(track):
    return COVER_DIR / f"{track_key(track)}.jpg"


_ffmpeg_lock = Lock()


@lru_cache(maxsize=1)
def ffmpeg_dir():
    """Folder holding an ffmpeg binary for yt-dlp (None = use the one on PATH)."""
    if (TOOLS_DIR / "ffmpeg.exe").is_file() and os.name == "nt":
        return str(TOOLS_DIR)
    if shutil.which("ffmpeg"):
        return None
    try:
        import imageio_ffmpeg
    except ImportError:
        return None
    src = Path(imageio_ffmpeg.get_ffmpeg_exe())
    target = DATA_DIR / "bin" / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
    with _ffmpeg_lock:
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=target.parent) as folder:
                temp = Path(folder) / target.name
                shutil.copy2(src, temp)
                temp.chmod(0o755)
                temp.replace(target)
    return str(target.parent)


def ffmpeg_exe():
    d = ffmpeg_dir()
    return str(Path(d) / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")) if d else shutil.which("ffmpeg")


def _clean(exc):
    text = re.sub(r"\x1b\[[0-9;]*m", "", str(exc)).replace("ERROR: ", "")
    return text.strip()[:240]


def fetch_cover(video_id, dest):
    """Save the YouTube thumbnail of a video as a cover image. True on success."""
    for name in ("maxresdefault", "mqdefault"):
        try:
            req = urllib.request.Request(f"https://i.ytimg.com/vi/{video_id}/{name}.jpg", headers=_UA)
            with urllib.request.urlopen(req, timeout=10) as r:
                data = r.read()
            if len(data) > 2000:
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data)
                return True
        except Exception:
            continue
    return False


def video_id_of(path, source_only=False, parsed=None):
    """YouTube id stored in the tags of a file downloaded by this app (or None)."""
    if not mutagen:
        return None
    try:
        f = parsed if parsed is not None else mutagen.File(path)
        tags=f.tags or {}
        if tags.get("TXXX:MZEKA_ID"):
            return str(tags["TXXX:MZEKA_ID"])
        if tags.get(metadata.SOURCE):
            return bytes(tags[metadata.SOURCE][0]).decode()
        # Do not stringify embedded pictures when scanning the library.
        for key, value in (f.tags or {}).items():
            if str(key).lower().startswith(("apic", "covr", "pic:", "metadata_block_picture")):
                continue
            if source_only:
                # Ignore links in song lyrics, descriptions and unrelated comments.
                field = str(key).casefold()
                if field not in {"purl", "txxx:purl", "wxxx:purl", "wxxx:url", "woas",
                                 "©url", "----:com.apple.itunes:purl", "webpage_url", "txxx:webpage_url"}:
                    continue
                m = re.search(r"https?://(?:(?:www|music|m)\.)?(?:youtube\.com/watch\?v=|youtu\.be/)"
                              r"([\w-]{11})(?![\w-])", str(value), re.I)
            else:
                m = re.search(r"(?:v=|youtu\.be/)([\w-]{11})(?![\w-])", str(value))
            if m:
                return m.group(1)
        return None
    except Exception:
        return None


def search_text(text):
    """Fold case, accents and separators for local song and artist searches."""
    plain = unicodedata.normalize("NFKD", text.casefold())
    return " ".join("".join(c if c.isalnum() else " " for c in plain
                            if not unicodedata.combining(c)).split())


SONG_EXTS = AUDIO_EXTS - {".mp4"}


def song_stamp(path):
    """Only regular, completed audio files directly inside the two music folders."""
    if (path.parent not in (LIBRARY_DIR, FALLBACK_DIR) or path.suffix.lower() not in SONG_EXTS
            or _TEMP_NAME.search(path.stem)):
        return None
    try:
        info = path.lstat()
    except OSError:
        return None
    if (not stat.S_ISREG(info.st_mode) or not info.st_size or
            getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)):
        return None
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def recycle_song(path, expected):
    # Recheck immediately before acting. No permanent-delete fallback on failure.
    if expected is None or song_stamp(path) != expected:
        return False
    return QFile(str(path)).moveToTrash()


class Library(QObject):
    changed = Signal()

    def __init__(self):
        super().__init__()
        try:
            LIBRARY_DIR.mkdir(parents=True, exist_ok=True)
        except OSError:
            FALLBACK_DIR.mkdir(parents=True, exist_ok=True)
        self.tracks = []
        self._meta = {}
        self._search = {}
        self._downloads_changed = False
        self._versions = {}
        self._sources = {}
        self._by_id = {}
        self._wav_ids = set()
        self.entry_paths={}
        self._confirmed = {}
        self._download_index = DATA_DIR / "audio_downloads.json"
        try:
            records = json.loads(self._download_index.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            records = {}
        self._downloads = records if isinstance(records, dict) else {}
        self.catalog_file = DATA_DIR / 'catalog.json'
        self.catalog = catalog.load(self.catalog_file)
        self._save_timer=QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.timeout.connect(self.persist)
        self._index_file=DATA_DIR/'media-index.json'
        self._cached_index=catalog.load(self._index_file)
        self.catalog.setdefault('added',{})
        self.refresh()

    def save_later(self):
        if not self._save_timer.isActive():
            self._save_timer.start(850)

    def persist(self):
        self._save_timer.stop()
        catalog.save(self.catalog_file,self.catalog)

    def refresh(self):
        files, versions = [], {}
        for root in (LIBRARY_DIR, FALLBACK_DIR):
            try:
                with os.scandir(root) as entries:
                    for entry in entries:
                        stem, ext = os.path.splitext(entry.name)
                        if ext.lower() not in AUDIO_EXTS or _TEMP_NAME.search(stem):
                            continue
                        try:
                            info = entry.stat()
                        except OSError:
                            continue
                        if info.st_size and stat.S_ISREG(info.st_mode):
                            p = root / entry.name
                            versions[p] = (info.st_mtime_ns, info.st_size)
                            files.append((info.st_mtime, p))
            except OSError:
                continue
        for item in self.catalog.get('imports',{}).values():
            path=Path(item['path'])
            if path in versions:
                continue
            try:
                st=path.stat()
                if not stat.S_ISREG(st.st_mode):
                    continue
            except OSError:
                continue
            versions[path]=(st.st_mtime_ns, st.st_size)
            files.append((st.st_mtime,path))
        # Watchers also fire for temporary files and after our explicit refresh.
        if versions == self._versions and not self._downloads_changed:
            return
        self._downloads_changed = False
        for p, signature in self._versions.items():
            if versions.get(p) != signature:
                self._meta.pop(p, None)
                self._search.pop(p, None)
                self._sources.pop(p, None)
        if self._cached_index:
            for path,stamp in versions.items():
                entry=self._cached_index.get(str(path))
                if (isinstance(entry,list) and len(entry)==3 and entry[0]==list(stamp)
                        and isinstance(entry[1],list) and len(entry[1])==4):
                    self._meta[path]=tuple(entry[1])
                    self._sources[path]=entry[2]
            self._cached_index.clear()
        self._versions = versions
        self._confirmed = {key: record for key, record in self._confirmed.items()
                           if versions.get(record[0]) == record[1]}
        self.tracks = [p for _, p in sorted(files, reverse=True)]
        self.entry_paths={track_entry(p):p for p in reversed(self.tracks)}
        self._by_id=None
        self._wav_ids.clear()
        self.index_sources({}, {})
        now=time.time()
        added=self.catalog['added']
        for i,p in enumerate(self.tracks):
            added.setdefault(str(p),now-i*0.000001)
        self.save_later()
        self.changed.emit()

    def note_download(self, track, path):
        """Remember a completed download even if its format has no readable source tag."""
        path = Path(path)
        try:
            st = path.stat()
        except OSError:
            return
        if path.parent not in (LIBRARY_DIR, FALLBACK_DIR) or not st.st_size:
            return
        self._downloads_changed = True
        if str(track) in self.catalog.get('stats',{}):
            self.catalog['stats'][str(path)]=self.catalog['stats'][str(track)]
        self.catalog.setdefault('source_ids',{})[track.key]=str(path)
        self.save_later()
        stamp = song_stamp(path)
        if stamp is not None:
            self._downloads[str(path)] = list(stamp)
            self._save_downloads()
        for key in (track.key, track.id):
            if key:
                self._confirmed[key] = (path, (st.st_mtime_ns, st.st_size))
                if path.suffix.lower()=='.wav':
                    self._wav_ids.add(key)

    def _save_downloads(self):
        # Preserve download provenance across launches, even for files without source tags.
        try:
            self._download_index.parent.mkdir(parents=True, exist_ok=True)
            data = json.dumps(self._downloads, ensure_ascii=False).encode("utf-8")
            output = QSaveFile(str(self._download_index))
            if output.open(QIODevice.OpenModeFlag.WriteOnly):
                if output.write(data) == len(data):
                    output.commit()
                else:
                    output.cancelWriting()
        except OSError:
            pass  # The downloaded track is still usable, and we can check its tags.

    def song_groups(self):
        """Freeze the exact files shown in the confirmation, independent of search results."""
        downloads, other = {}, {}
        imported={v.get('path') for v in self.catalog.get('imports',{}).values()}
        for path in self.tracks:
            if str(path) in imported:
                continue
            stamp = song_stamp(path)
            if stamp is None:
                continue
            known = self._downloads.get(str(path)) == list(stamp)
            if not known and path.suffix.lower() in (".mp3", ".m4a"):
                # Old versions wrote source URLs into media tags, without an index.
                known = bool(video_id_of(path, source_only=True))
            (downloads if known else other)[path] = stamp
        return downloads, other

    def finish_recycling(self, removed):
        for path in removed:
            self._downloads.pop(str(path), None)
        if removed:
            self._save_downloads()
        self.refresh()

    def missing_source_tags(self):
        return [p for p in self.tracks if p not in self._sources
                and p.suffix.lower() in (".mp3", ".mp4", ".m4a", ".wav")]

    def index_sources(self, versions, sources):
        # A download or deletion may have happened while the worker was reading tags.
        for path, vid in sources.items():
            if self._versions.get(path) == versions.get(path):
                self._sources[path] = vid
        if self._by_id is None and not self.missing_source_tags():
            self._by_id = {}
            for path in self.tracks:
                vid = self._sources.get(path)
                if vid:
                    self._by_id.setdefault(vid, path)
                    if path.suffix.lower()=='.wav':
                        self._wav_ids.add(vid)

    def skip_download(self, track, kind, search=False):
        """Batch downloads skip all saved tracks. An explicit search may add a WAV copy."""
        path = self.saved_path(track, cached_only=True)
        if search and kind == 'wav':
            return (track.id in self._wav_ids or track.key in self._wav_ids
                    or (path is not None and path.suffix.lower()=='.wav'))
        return path is not None

    def saved_path(self, track, cached_only=False):
        """Use a real library path or exact source ID. Stream cache entries never qualify."""
        if not isinstance(track, StreamTrack):
            return track if track in self._versions else None
        saved=self.catalog.get('source_ids',{}).get(track.key)
        if saved and Path(saved) in self._versions:
            return Path(saved)
        for key in (track.id, track.key):
            if key in self._confirmed:

                path, stamp = self._confirmed[key]
                if self._versions.get(path) == stamp or (self._downloads_changed and path.is_file()):
                    return path
        if self._by_id is None:
            if cached_only:

                return None
            self.index_sources(self._versions, {p: video_id_of(p) for p in self.missing_source_tags()})
        return self._by_id.get(track.id or track.key)

    def search_key(self, path):
        if path not in self._search:
            artist, _, title, album = self._meta.get(path,(None,None,None,None))
            self._search[path] = search_text(" ".join((path.name, artist or "", title or "", album or "")))
        return self._search[path]

    def _read(self, path):
        if path not in self._meta:
            artist = length = title = album = None
            if mutagen:
                try:
                    f = mutagen.File(path)
                    length = f.info.length
                    data=metadata.read(f)
                    artist,title,album=data['artist'],data['title'],data['album']
                except Exception:
                    pass
            self._meta[path] = (artist, length, title, album)
            self._search.pop(path,None)
        return self._meta[path]

    def fast_names(self,path):
        if isinstance(path,StreamTrack) or path in self._meta:
            return self.names(path)
        return metadata.clean(path.stem)

    def known_duration(self,path):
        if isinstance(path,StreamTrack) or path in self._meta:
            return self.duration(path)
        return None

    def accept_index(self,batch):
        for path,(version,tags,vid) in batch.items():
            if self._versions.get(path)==version:
                self._meta[path]=tags
                self._sources[path]=vid
                self._search.pop(path,None)
        self.index_sources({}, {})

    def duration(self, path):
        if isinstance(path, StreamTrack):
            return path.duration
        return self._read(path)[1]

    def names(self, path):
        """(title, artist) for display. 'Artist - Song' file names are split."""
        if isinstance(path, StreamTrack):
            return metadata.clean(path.title,path.channel)
        artist,_,title,_ = self._read(path)
        name,by=metadata.clean(title or path.stem,artist)
        return name or path.stem, by or metadata.clean(path.stem)[1]

    def delete(self, path):
        if path.parent not in (LIBRARY_DIR,FALLBACK_DIR):
            self.catalog.setdefault('excluded',[]).append(str(path))
            self.catalog.get('imports',{}).pop(str(path),None)
            self.persist()
        else:
            path.unlink()
        cover_path(path).unlink(missing_ok=True)
        self.refresh()


def fmt_total(seconds):
    """Length of a playlist: '48min' or '2h 18min'."""
    if seconds < 60:
        return "under 1min"
    h, m = divmod(round(seconds / 60), 60)
    return f"{h}h {m:02d}min" if h else f"{m}min"


def safe_filename(text):
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", text).strip(" .")[:120].rstrip(" .") or "track"
    if re.fullmatch(r"CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9]", name.split(".")[0], re.I):
        name = "_" + name
    return name


def local_file(filename):
    for root in (LIBRARY_DIR, FALLBACK_DIR):
        path = root / filename
        try:
            if path.is_file():
                return path
        except OSError:
            continue
    return None


def _publish_file(source, target):
    """Never overwrite another song. Rename locally or stage a copy on another volume."""
    import errno
    def commit(path):
        if os.name == "nt":
            path.rename(target)  # fails if the target already exists on Windows
        else:
            os.link(path, target)

    try:
        commit(source)
    except OSError as exc:
        if exc.errno != errno.EXDEV and getattr(exc, "winerror", None) != 17:
            raise
        part = tempfile.NamedTemporaryFile(dir=target.parent, prefix="Mzeka-", suffix=".part", delete=False)
        try:
            with part, source.open("rb") as data:
                shutil.copyfileobj(data, part, 1024 * 1024)
            commit(Path(part.name))
        finally:
            try:
                Path(part.name).unlink(missing_ok=True)
            except OSError:
                pass


def publish_download(source, stem, vid):
    """Keep conversion separate from the user's music directory."""
    failures = []
    for root in (LIBRARY_DIR, FALLBACK_DIR):
        try:
            root.mkdir(parents=True, exist_ok=True)
            count = 0
            while True:
                extra = "" if not count else f" ({count})"
                path = root / f"{stem}{extra}{source.suffix}"
                existing = local_file(path.name)
                if existing is not None:
                    if existing.stat().st_size and video_id_of(existing) == vid:
                        return existing
                    count += 1
                    continue
                try:
                    _publish_file(source, path)
                    return path
                except FileExistsError:
                    count += 1
        except OSError as exc:
            failures.append(f"{root} ({exc.strerror or exc})")
    raise RuntimeError("Could not save the finished file. Check folder access and free space. " +
                       " / ".join(failures))


def track_entry(track):
    """How a song is stored in playlists / history: a file name, or a dict for streamed songs."""
    if isinstance(track, StreamTrack):
        return {"key": track.key, "title": track.title, "artist": track.channel,
                "id": track.id, "duration": track.duration, "query":track.query,
                "url":track.url, "art_url":track.art_url}
    return track.name if track.parent in (LIBRARY_DIR,FALLBACK_DIR) else str(track)


def entry_to_track(e):
    if isinstance(e, str):
        return local_file(e)
    return StreamTrack(id=e.get("id"), title=e.get("title", ""), channel=e.get("artist", ""),
                       duration=e.get("duration"), key=e["key"], query=e.get('query'),
                       url=e.get('url',''),art_url=e.get('art_url',''))


# ---- Playlists --------------------------------------------------------------------------
# Stored as JSON: {"name": [entry, ...]}. An entry is either a file name in the library
# ("song.mp3") or a dict for a streamed song: {"key", "title", "artist", "id", "duration"}.
def _ident(entry):
    return entry if isinstance(entry, str) else entry["key"]


class Playlists(QObject):
    changed = Signal()

    def __init__(self, library):
        super().__init__()
        self.library = library
        self.awaiting_art = set()
        self.file = DATA_DIR / "playlists.json"
        self.cover_index = DATA_DIR / "playlist_covers.json"       # {"playlist name": "picture.jpg"}
        try:
            self.data = json.loads(self.file.read_text(encoding="utf-8"))
        except Exception:
            self.data = {}
        try:
            self.covers = json.loads(self.cover_index.read_text(encoding="utf-8"))
        except Exception:
            self.covers = {}
        self._later = QTimer(self)
        self._later.setSingleShot(True)
        self._later.setInterval(900)
        self._later.timeout.connect(self.changed.emit)
        self.prefs_file = DATA_DIR / "playlist_prefs.json"
        try:
            self.prefs = json.loads(self.prefs_file.read_text(encoding="utf-8"))
        except Exception:
            self.prefs = {}

    # -- custom playlist pictures
        self.data={catalog.LIKED:self.data.get(catalog.LIKED,[]),**self.data}
        self._index_order()
        library.playlists=self

    def like(self,track):
        if self.contains(catalog.LIKED,track):
            saved=self.library.saved_path(track)
            keys={_ident(track_entry(track))}
            if saved:
                keys.add(track_entry(saved))
            self.data[catalog.LIKED]=[entry for entry in self.data[catalog.LIKED]
                if _ident(entry) not in keys and not (isinstance(entry,dict) and self.library.saved_path(entry_to_track(entry))==saved and saved is not None)]
            self._save()
        else:
            self.add(catalog.LIKED,track)

    def cover_for(self, name):
        """Path of the picture the user chose for a playlist, or None."""
        fn = self.covers.get(name)
        p = PLAYLIST_COVER_DIR / fn if fn else None
        return p if p and p.exists() else None

    def _drop_cover_file(self, name):
        fn = self.covers.pop(name, None)
        if fn:
            (PLAYLIST_COVER_DIR / fn).unlink(missing_ok=True)

    def set_cover(self, name, source):
        """Use an image file as the playlist's picture (centre-cropped to a square)."""
        img = QImage(str(source))
        if img.isNull() or name not in self.data:
            return False
        side = min(img.width(), img.height())
        img = img.copy((img.width() - side) // 2, (img.height() - side) // 2, side, side)
        img = img.scaled(640, 640, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        PLAYLIST_COVER_DIR.mkdir(parents=True, exist_ok=True)
        fn = hashlib.md5(f"{name}{time.time()}".encode("utf-8")).hexdigest()[:12] + ".jpg"
        if not img.save(str(PLAYLIST_COVER_DIR / fn), "JPG", 90):
            return False
        self._drop_cover_file(name)
        self.covers[name] = fn
        self._write()
        self.changed.emit()
        return True

    def clear_cover(self, name):
        self._drop_cover_file(name)
        self._write()
        self.changed.emit()

    def _index_order(self):
        # Keep chronological order independent of the user's manual arrangement.
        created=self.library.catalog.setdefault('created',{})
        now=time.time()
        for i,name in enumerate(self.data):
            created.setdefault(name,now+i*.000001)
        self._liked={_ident(e) for e in self.data.get(catalog.LIKED,[])}
        for name,entries in self.data.items():
            order=self.prefs.setdefault(name,{}).setdefault('order',{})
            keys=[_ident(e) for e in entries]
            for key in order.keys()-set(keys):
                del order[key]
            serial=max(order.values(),default=-1)+1
            for key in keys:
                if key not in order:
                    order[key]=serial
                    serial+=1

    def _write(self):
        self._index_order()
        self.library.save_later()
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        self.file.write_text(json.dumps(self.data, indent=2, ensure_ascii=False), encoding="utf-8")
        self.cover_index.write_text(json.dumps(self.covers, indent=2, ensure_ascii=False), encoding="utf-8")
        self.prefs_file.write_text(json.dumps(self.prefs, indent=2, ensure_ascii=False), encoding="utf-8")

    def _save(self):
        self._write()
        self.changed.emit()

    def create(self, name):
        if not name or name in self.data:
            return False
        self.data[name] = []
        self._save()
        return True

    def rename(self, old, new):
        if old==catalog.LIKED:
            return False
        if not new or new in self.data:
            return False
        self.data = {(new if k == old else k): v for k, v in self.data.items()}
        created=self.library.catalog['created']
        created[new]=created.pop(old,time.time())
        if old in self.covers:
            self.covers[new] = self.covers.pop(old)
        if old in self.prefs:
            self.prefs[new] = self.prefs.pop(old)
        self._save()
        return True

    def delete(self, name):
        if name==catalog.LIKED:
            return
        self.data.pop(name, None)
        self.library.catalog['created'].pop(name,None)
        self.prefs.pop(name, None)
        self._drop_cover_file(name)
        self._save()

    def contains(self, name, track):
        keys = {_ident(track_entry(track))}
        if isinstance(track, StreamTrack):
            saved=self.library.saved_path(track,cached_only=True)
            if saved:
                keys.add(track_entry(saved))
        if name==catalog.LIKED:
            return not self._liked.isdisjoint(keys)
        return any(_ident(e) in keys for e in self.data.get(name, ()))

    def add(self, name, track):
        if name not in self.data or self.contains(name, track):
            return
        saved=self.library.saved_path(track,cached_only=True) if isinstance(track,StreamTrack) else None
        self.data[name].append(track_entry(saved or track))
        if isinstance(track, StreamTrack) and track.id:
            if track.thumb:
                save_preview(track,track.thumb)
            elif track.key == track.id and not track.url and not cover_path(track).exists():
                self.awaiting_art.add(track.id)
        self._save()

    def add_many(self, name, tracks):
        have = {_ident(e) for e in self.data[name]}
        for t in tracks:
            e=track_entry(self.library.saved_path(t,cached_only=True) or t)
            if _ident(e) not in have:
                self.data[name].append(e)
                have.add(_ident(e))
        self._save()

    def replace_with_local(self, key, filename):
        """A streamed song was downloaded: every playlist now points to the file instead."""
        for name, entries in self.data.items():
            hit = [i for i, e in enumerate(entries) if isinstance(e, dict) and e["key"] == key]
            if not hit:
                continue
            if filename in entries:
                entries.pop(hit[0])
            else:
                entries[hit[0]] = filename
                order=self.prefs.get(name,{}).get('order',{})
                if key in order:
                    order[filename]=order.pop(key)
        self._write()
        self._later.start()                    # tell the UI once, after a burst of downloads

    def remote_tracks(self, name):
        return [t for t in self.tracks(name) if isinstance(t, StreamTrack)
                and not self.library.saved_path(t,cached_only=True)]

    def remove(self, name, ident):
        self.data[name] = [e for e in self.data[name] if _ident(e) != ident]
        self._save()

    def import_playlist(self, name, entries):
        """Create a playlist from imported entries (name is made unique). Returns the final name."""
        final, n = name, 2
        while final in self.data:
            final, n = f"{name} ({n})", n + 1
        self.data[final] = list(entries)
        self._save()
        return final

    def tracks(self, name, limit=None):
        songs = []
        for entry in self.data.get(name, []):
            track=self.library.entry_paths.get(entry) if isinstance(entry,str) else entry_to_track(entry)
            if track is not None:
                songs.append(track)
                if len(songs) == limit:
                    break
        return songs

    # -- per-playlist sort choice ("added", "title", "artist", "short", "long")
    def sort_for(self, name):
        return self.prefs.get(name, {}).get("sort", "manual")

    def set_sort(self, name, key):
        self.prefs.setdefault(name, {})["sort"] = key
        self._write()
        self.changed.emit()

    def remember(self, track):
        """Remember the YouTube match of an imported song so it is not searched again."""
        changed = False
        for entries in self.data.values():
            for e in entries:
                if isinstance(e, dict) and e["key"] == track.key and track.id and not e.get("id"):
                    e["id"] = track.id
                    changed = True
        if changed:
            self._write()


# ---- Recently played (songs + playlists) -----------------------------------------------
class Recents(QObject):
    changed = Signal()
    playlist_changed = Signal()
    LIMIT_TRACKS, LIMIT_PLAYLISTS = 20, 12

    def __init__(self):
        super().__init__()
        self.file = DATA_DIR / "recents.json"
        try:
            self.data = json.loads(self.file.read_text(encoding="utf-8"))
        except Exception:
            self.data = {}
        self.data.setdefault("tracks", [])
        self.data.setdefault("playlists", [])

    def _save(self, emit=True):
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        self.file.write_text(json.dumps(self.data, ensure_ascii=False), encoding="utf-8")
        if emit:
            self.changed.emit()

    def track_played(self, track):
        e = track_entry(track)
        rest = [x for x in self.data["tracks"] if _ident(x) != _ident(e)]
        if self.data["tracks"] and self.data["tracks"][0] == e:
            return
        self.data["tracks"] = ([e] + rest)[: self.LIMIT_TRACKS]
        self._save()

    def playlist_played(self, name):
        rest = [n for n in self.data["playlists"] if n != name]
        if self.data["playlists"] and self.data["playlists"][0] == name:
            return
        self.data["playlists"] = ([name] + rest)[: self.LIMIT_PLAYLISTS]
        self._save(emit=False)
        self.playlist_changed.emit()

    def tracks(self):
        return [t for t in (entry_to_track(e) for e in self.data["tracks"]) if t is not None]

    def playlists(self, existing):
        return [n for n in self.data["playlists"] if n in existing]

    def remember(self, track):
        """Keep the YouTube match of a streamed song that had no id yet."""
        hit = False
        for e in self.data["tracks"]:
            if isinstance(e, dict) and e["key"] == track.key and track.id and not e.get("id"):
                e["id"] = track.id
                hit = True
        if hit:
            self._save(emit=False)


# ---- Playback engine -----------------------------------------------------------------
from .audio import Deck, profile, settings
class Engine(QObject):
    track_changed = Signal(object)      # Path, StreamTrack or None
    state_changed = Signal(bool)        # True while playing
    position = Signal(int, int)         # position ms, duration ms
    modes_changed = Signal()
    volume_changed = Signal(int)
    error = Signal(str)
    status = Signal(str)                # short messages such as "Loading from YouTube…"
    art_ready = Signal(object)
    resolved = Signal(object)           # a streamed song got its YouTube id
    queue_changed = Signal()
    def __init__(self, library=None):
        super().__init__()
        self.library = library
        self.devices = QMediaDevices()                      # watches for headphones being plugged in
        self._manual_device = False
        self.device=QMediaDevices.defaultAudioOutput()
        self.cfg=settings(library.catalog if library else {})
        self.volume=80
        self.priority=[]
        self.restoring=False
        self.tail=None
        self.token=0
        self.plan=None
        self.queue_changed.connect(self._invalidate)
        self.modes_changed.connect(self._invalidate)
        self.player=self._deck()
        self.queue, self.index, self.history = [], -1, []
        self.shuffle, self.repeat = False, 0                # repeat: 0 off, 1 all, 2 one
        self._want_play = False
        self._stream_mode = None                            # "url" (direct) or "file" (cached copy)
        self._workers = set()
        self.devices.audioOutputsChanged.connect(self._follow_default)

    # -- output device
    def _follow_default(self):
        ids = [d.id() for d in QMediaDevices.audioOutputs()]
        if not self._manual_device or self.audio.device().id() not in ids:
            self._manual_device = False
            self.set_device(QMediaDevices.defaultAudioOutput(), False)

    @property
    def audio(self):
        return self.player.audio

    def set_device(self, device, manual=True):
        self._manual_device=manual
        self.device=device
        self.audio.setDevice(device)
        if self.tail:
            self.tail.audio.setDevice(device)
        if self.player.graph:
            self._reload()

    def graph_for(self, track):
        if self.library is None:
            return ''
        path=self.library.saved_path(track,cached_only=True) or track
        record=self.library.catalog.get('gain',{}).get(str(path))
        return profile(self.cfg,record[1] if record else 0.)

    def configure(self, cfg, persist=True):
        if cfg['crossfade']!=self.cfg['crossfade']:
            self._invalidate()
        self.cfg=cfg
        self.library.catalog['audio']=cfg
        if persist:
            self.library.persist()
        else:
            self.library.save_later()
        if not cfg['crossfade']:
            self._finish_mix()
        if self.tail:
            self.tail.update_profile(self.graph_for(self.tail.track))
        if self.current and not self.player.update_profile(self.graph_for(self.current)):
            self._reload()

    def _reload(self):
        pos=self.player.position()
        src=self.player.source()
        if not src.isEmpty():
            self._finish_mix()
            self._source(src,pos)

    def _deck(self):
        deck=Deck(self)
        deck.positionChanged.connect(lambda p: self._tick(p) if deck is self.player else None)
        deck.durationChanged.connect(lambda d: self.position.emit(deck.position(),d) if deck is self.player else None)
        deck.playing.connect(lambda b: self.state_changed.emit(b) if deck is self.player else None)
        deck.ended.connect(lambda: self._ended() if deck is self.player else None)
        deck.failed.connect(lambda m: self._failed(m) if deck is self.player else None)
        return deck

    def _finish_mix(self):
        if self.tail:
            self.tail.dispose()
            self.tail=None
            self.player.weight=1.
            self.player.apply_volume()

    def _invalidate(self):
        self.plan=None

    def _prepare(self):
        # Resolve the exact next stream while the outgoing track still has time.
        nxt=self._next_index(True)
        plan=self.plan={'index':nxt,'src':None}
        if nxt is None:
            return
        track=self.queue[nxt]
        if not isinstance(track,StreamTrack) or self.library.saved_path(track,cached_only=True):
            return
        worker=StreamWorker(track,'url')
        worker.ready.connect(lambda src:plan.update(src=src))
        worker.art_ready.connect(self.art_ready)
        self._workers.add(worker)
        worker.finished.connect(lambda:self._workers.discard(worker))
        worker.start()

    def _tick(self,pos):
        length=self.player.duration()
        if abs(pos-getattr(self,'_last_position',-1000))>=40 or pos==0 or pos>=length:
            self.position.emit(pos,length)
            self._last_position=pos
        if not self._want_play or not self.player.isPlaying() or not pos:
            return
        if self.tail:
            part=min(1.,pos/self.fade_ms)
            self.player.weight=part
            self.tail.weight=1-part
            self.set_levels()
            if part>=1 or not self.tail.isPlaying():
                self._finish_mix()
            return
        left=length-pos
        fade=min(length//2,1000*self.cfg['crossfade'])
        if fade and self.plan is None and 0<left<=fade+10000:
            self._prepare()
        if 0<left<=fade:
            nxt=self.plan['index']
            if nxt is not None:
                self._advance_to(nxt,left)

    def _ended(self):
        if self._want_play:
            nxt=self._next_index(True)
            if nxt is None:
                self._want_play=False
                self._finish_mix()
                self.player.stop()
                self.state_changed.emit(False)
            else:
                self._advance_to(nxt)

    def _failed(self,msg):
        if isinstance(self.current,StreamTrack) and self._stream_mode=='url':
            self._start_stream(self.current,'file',self.player.position())
        else:
            self._want_play=False
            self._stream_mode=None
            self._finish_mix()
            self.state_changed.emit(False)
            self.error.emit(msg)

    def save(self):
        catalog.save(DATA_DIR/'session.json',dict(queue=[track_entry(t) for t in self.queue],
            index=self.index,history=self.history[-500:],priority=self.priority,volume=self.volume,
            shuffle=self.shuffle,repeat=self.repeat,position=self.player.position()))

    def shutdown(self):
        try:
            self.save()
            if self.library:
                self.library.persist()
        except OSError:
            pass
        self.token+=1
        self._want_play=False
        self._finish_mix()
        self.player.stop()

    def restore(self):
        data=catalog.load(DATA_DIR/'session.json')
        self.set_volume(data.get('volume',80))
        self.shuffle=data.get('shuffle',False)
        self.repeat=data.get('repeat',0)
        self.modes_changed.emit()
        indices={}
        for i,e in enumerate(data.get('queue',[])):
            try:
                t=entry_to_track(e)
            except (KeyError,TypeError,AttributeError):
                continue
            if t:
                indices[i]=len(self.queue)
                self.queue.append(t)
        self.history=[indices[i] for i in data.get('history',[]) if i in indices]
        self.priority=[indices[i] for i in data.get('priority',[]) if i in indices]
        if self.queue:
            idx=data.get('index',0)
            self.restoring=True
            try:
                self._load(indices.get(idx,0),False,data.get('position',0) if idx in indices else 0)
            finally:
                self.restoring=False


    # -- queue / transport
    @property
    def current(self):
        return self.queue[self.index] if 0 <= self.index < len(self.queue) else None

    def release_song(self, path):
        """Release the playback handle only for the file being recycled."""
        if self.tail and self.tail.source().toLocalFile()==str(path):
            self._finish_mix()
        source = self.player.source()
        if not source.isLocalFile() or Path(source.toLocalFile()) != path:
            return None
        state = (source, self.player.position(), self._want_play)
        self._want_play = False
        self.player.stop()
        self.player.setSource(QUrl())
        return state

    def restore_song(self, state):
        source, position, self._want_play = state
        self.player.setSource(source)
        self.player.setPosition(position)
        if self._want_play:
            self.player.play()

    def prune_queue(self, removed, released=None):
        """Keep unaffected playback and remap shuffle history after a batch removal."""
        if not removed:
            return
        keep = [i for i, track in enumerate(self.queue)
                if track is not released and (isinstance(track, StreamTrack) or track not in removed)]
        if len(keep) == len(self.queue):
            return
        self._reorder(keep)

    def _reorder(self,order):
        mapping={old:new for new,old in enumerate(order)}
        self.queue=[self.queue[i] for i in order]
        self.history=[mapping[i] for i in self.history if i in mapping]
        self.priority=[mapping[i] for i in self.priority if i in mapping]
        if self.index not in mapping:
            self._load(min(self.index,len(order)-1) if order else -1,self._want_play)
        else:
            self.index=mapping[self.index]
            self.queue_changed.emit()

    def move(self,old,new):
        if min(old,new)>=0 and max(old,new)<len(self.queue):
            order=list(range(len(self.queue)))
            order.insert(new,order.pop(old))
            self._reorder(order)

    def remove(self,index):
        self._reorder([i for i in range(len(self.queue)) if i!=index])

    def clear(self):
        self._reorder([])

    def enqueue(self,track,first=False):
        i=self.index+1 if first else len(self.queue)
        self.queue=self.queue[:i]+[track]+self.queue[i:]
        self.history=[j+(j>=i) for j in self.history]
        self.priority=[j+(j>=i) for j in self.priority]
        if self.index<0:
            self._load(0,False)
            return
        if first:
            self.priority.insert(0,i)
        self.queue_changed.emit()

    def play_queue(self, tracks, index):
        if tracks:
            self.queue,self.history,self.priority=list(tracks),[],[]
            self._load(index)

    def jump(self,index):
        if 0<=index<len(self.queue):
            self._advance_to(index)

    def _advance_to(self,index,fade=0):
        if self.index>=0 and self.index!=index:
            self.history.append(self.index)
        self._load(index,fade=fade)

    def _load(self,index,play=True,ms=0,fade=0):
        prefetched=self.plan.get('src') if fade and self.plan and self.plan['index']==index else None
        self.token+=1
        self._want_play=False
        self._finish_mix()
        old=self.player
        self.player=self._deck()
        if fade:
            self.tail=old
            self.fade_ms=max(1,fade)
            self.player.weight=0.
            self.player.apply_volume()
        else:
            old.dispose()
        self.index=index
        self.priority=[j for j in self.priority if j!=index]
        track=self.current
        self.player.track=track
        self._stream_mode=None
        self._want_play=bool(track and play)
        if track and self.library:
            self.player.hint=int(1000*(self.library.duration(track) or 0))
        self.track_changed.emit(track)
        self.queue_changed.emit()
        self.state_changed.emit(False)
        self.position.emit(ms,self.player.hint)
        if track is None:
            return
        local=self.library.saved_path(track,cached_only=True) if self.library else None
        if isinstance(track,StreamTrack) and not local:
            self.player.pending=ms
            if prefetched:
                self.resolved.emit(track)
                online=prefetched.startswith('http')
                self._stream_mode='url' if online else 'file'
                self._source(QUrl(prefetched) if online else QUrl.fromLocalFile(prefetched),ms)
            elif play:
                self._start_stream(track,'url',ms)
        else:
            self._source(QUrl.fromLocalFile(str(local or track)),ms)

    def _source(self,src,ms):
        self.player.setSource(src)
        if ms:
            self.player.setPosition(ms)
        if self._want_play:
            self.player.play()

    def _start_stream(self,track,mode,ms):
        self._stream_mode=mode
        self.status.emit('Loading…')
        w=StreamWorker(track,mode)
        token=self.token
        def ready(src):
            if token!=self.token:
                return
            self.resolved.emit(track)
            online=src.startswith('http')
            self._stream_mode='url' if online else 'file'
            if self.tail:
                self.fade_ms=max(1,self.tail.duration()-self.tail.position())
            self._source(QUrl(src) if online else QUrl.fromLocalFile(src),ms)
        def failed(msg):
            if token==self.token:
                self._stream_mode=None
                self._failed(msg)
        w.art_ready.connect(self.art_ready)
        w.ready.connect(ready)
        w.failed.connect(failed)
        self._workers.add(w)
        w.finished.connect(lambda: self._workers.discard(w))
        w.start()

    def toggle(self):
        if self.current is None:
            return
        self._want_play=not self._want_play
        if self.player.source().isEmpty():
            if self._stream_mode is None and self._want_play:
                self._load(self.index,True,self.player.position())
            return
        for d in (self.player,self.tail):
            if d:
                d.play() if self._want_play else d.pause()

    def _next_index(self,auto):
        if not self.queue:
            return None
        if auto and self.repeat==2:
            return self.index
        if self.priority:
            return self.priority[0]
        if self.shuffle and len(self.queue)>1:
            return random.choice([i for i in range(len(self.queue)) if i!=self.index])
        if self.index+1<len(self.queue):
            return self.index+1
        if not auto or self.repeat:
            return 0

    def next(self):
        index=self._next_index(False)
        if index is not None:
            self._advance_to(index)

    def prev(self):
        if not self.queue:
            return
        if self.player.position()>3000:
            self.seek(0)
        else:
            self._load(self.history.pop() if self.history else (self.index-1)%len(self.queue))

    def seek(self,ms):
        self._finish_mix()
        self._invalidate()
        self.player.setPosition(ms)

    def set_levels(self):
        self.player.apply_volume()
        if self.tail:
            self.tail.apply_volume()

    def set_volume(self,percent):
        self.volume=max(0,min(100,percent))
        self.set_levels()
        self.volume_changed.emit(percent)

    def toggle_shuffle(self):
        self.shuffle = not self.shuffle
        self.modes_changed.emit()

    def cycle_repeat(self):
        self.repeat = (self.repeat + 1) % 3
        self.modes_changed.emit()


# ---- Background workers (never block the UI) --------------------------------------------
def cache_embedded_cover(path, parsed=None):
    """Read the local sleeve first. Never change the original audio file."""
    if mutagen is None:
        return False
    try:
        audio = parsed if parsed is not None else mutagen.File(path)
        data=metadata.art(audio)
        if not data:
            return False
        image = QImage.fromData(data)
        if image.isNull():
            return False
        if max(image.width(), image.height()) > 1100:
            image = image.scaled(1100, 1100, Qt.AspectRatioMode.KeepAspectRatio,
                                 Qt.TransformationMode.SmoothTransformation)
        target = cover_path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        return image.save(str(target), "JPEG", 93)
    except Exception:
        return False


class CoverWorker(QThread):
    """One background pass builds the search index, source IDs and missing covers."""
    got=Signal(object)
    indexed=Signal(object)
    ready=Signal()

    def __init__(self,library,paths):
        super().__init__()
        self.versions=library._versions
        self.paths=paths
        self.known={p:(library._meta[p],library._sources[p])
                    for p in library._meta if p in library._sources}
        self.cache=library._index_file

    def run(self):
        batch={}
        missing=[]
        dirty=False
        for p in self.paths:
            if self.isInterruptionRequested():
                return
            version=self.versions[p]
            cached=cover_path(p).exists()
            if p in self.known:
                if not cached and self.known[p][1] and not self.known[p][1].startswith('sc_'):
                    missing.append((p,self.known[p][1]))
                continue
            try:
                audio=mutagen.File(p)
                if audio is None:
                    continue
                fields=metadata.read(audio)
                tags=(fields['artist'],audio.info.length,fields['title'],fields['album'])
                vid=video_id_of(p,parsed=audio)
            except (OSError,ValueError,TypeError,AttributeError,mutagen.MutagenError):
                continue
            self.known[p]=(tags,vid)
            batch[p]=(version,tags,vid)
            dirty=True
            if not cached:
                if cache_embedded_cover(p,parsed=audio):
                    self.got.emit(p)
                elif vid and not vid.startswith('sc_'):
                    missing.append((p,vid))
            if len(batch)>=128:
                self.indexed.emit(batch)
                batch={}
        if batch:
            self.indexed.emit(batch)
        if dirty and not self.isInterruptionRequested():
            try:
                catalog.save(self.cache,{str(p):[v,*self.known[p]] for p,v in self.versions.items()
                                         if p in self.known})
            except OSError:
                pass
        self.ready.emit()
        for p,vid in missing:
            if self.isInterruptionRequested():
                return
            if fetch_cover(vid,cover_path(p)):
                self.got.emit(p)


def save_preview(track, data):
    """Persist only artwork for selected tracks. Never overwrite a higher-quality cover."""
    dest = cover_path(track)
    if not data or (dest.exists() and QImageReader(str(dest)).canRead()):
        return False
    image = QImage.fromData(data)
    if image.isNull():
        return False
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        output = QSaveFile(str(dest))
        if output.open(QIODevice.OpenModeFlag.WriteOnly):
            if image.save(output, "JPEG", 91):
                return output.commit()
            output.cancelWriting()
    except OSError:
        pass
    return False


def thumbnail_urls(entry):
    """Use the search provider's image first and keep alternate hosts for missing covers."""
    vid = entry["id"]
    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", vid):
        return ()
    candidates = []
    for image in entry.get("thumbnails") or ():
        if isinstance(image, dict) and image.get("url"):
            width = image.get("width")
            candidates.append((abs(width - 320) if isinstance(width, (int, float)) else 999, image["url"]))
    if entry.get("thumbnail"):
        candidates.append((1000, entry["thumbnail"]))
    urls = []
    for _, url in sorted(candidates, key=lambda item: item[0]):
        if isinstance(url, str) and re.match(r"^https://(?:i[0-9]*\.ytimg\.com|img\.youtube\.com)/", url):
            urls.append(url)
            break
    urls += [f"https://i.ytimg.com/vi/{vid}/mqdefault.jpg",
             f"https://img.youtube.com/vi/{vid}/hqdefault.jpg"]
    return tuple(dict.fromkeys(urls))


class SearchPrepWorker(QThread):
    """Read uncached local tags without delaying the first results."""
    ready = Signal(object, object)

    def __init__(self, library):
        super().__init__()
        self.versions = library._versions
        self.paths = library.missing_source_tags()

    def run(self):
        result = {}
        for path in self.paths:
            if self.isInterruptionRequested():
                return
            result[path] = video_id_of(path)
        self.ready.emit(self.versions, result)


class SearchWorker(QThread):
    done = Signal(list)
    failed = Signal(str)

    def __init__(self, query):
        super().__init__()
        self.query = query

    def run(self):
        try:
            from yt_dlp import YoutubeDL
            opts = {**ydl_options(), "extract_flat": True, "skip_download": True,
                    "playlistend": SEARCH_LIMIT, "socket_timeout": 8,
                    "extractor_retries": 1, "retries": 1}
            with YoutubeDL(opts) as ydl:
                info = ydl.extract_info(f"ytsearch{SEARCH_LIMIT}:{self.query}", download=False)
            items, seen = [], set()
            for e in info.get("entries") or []:
                if e and e.get("id") and e["id"] not in seen:
                    seen.add(e["id"])
                    items.append({
                        "id": e["id"],
                        "title": e.get("title") or "Untitled",
                        "channel": e.get("channel") or e.get("uploader") or "",
                        "duration": e.get("duration"),
                        "thumb": thumbnail_urls(e),
                    })
            self.done.emit(items)
        except Exception as exc:
            self.failed.emit(_clean(exc))


class ThumbWorker(QThread):
    """Fetch in parallel and deliver each valid result immediately, independent of row order."""
    got = Signal(str, object)
    pool = ThreadPoolExecutor(max_workers=8, thread_name_prefix="covers")
    LIMIT = 1024 * 1024

    def __init__(self, items):
        super().__init__()
        self.items = items

    def fetch(self, entry):
        vid, paths, urls = entry
        for path in paths:
            if self.isInterruptionRequested():
                return
            try:
                if not path.is_file():
                    continue
                image = QImageReader(str(path))
                size = image.size()
                if not size.isValid():
                    continue
                if size.width() > 480:
                    image.setScaledSize(size.scaled(480, 480, Qt.AspectRatioMode.KeepAspectRatio))
                art = image.read()
                if not art.isNull():
                    buffer = QBuffer()
                    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
                    if art.save(buffer, "JPEG", 90):
                        return vid, bytes(buffer.data())
            except OSError:
                continue
        for url in urls:
            if self.isInterruptionRequested():
                return
            try:
                req = urllib.request.Request(url, headers=_UA)
                with urllib.request.urlopen(req, timeout=3) as response:
                    data = response.read(self.LIMIT + 1)
                if len(data) <= self.LIMIT and not QImage.fromData(data).isNull():
                    return vid, data
            except Exception:
                continue

    def run(self):
        pending = [self.pool.submit(self.fetch, entry) for entry in self.items]
        for future in as_completed(pending):
            if self.isInterruptionRequested():
                for other in pending:
                    other.cancel()
                break
            try:
                result = future.result()
            except Exception:
                continue
            if result:
                self.got.emit(*result)




def sound_url(url):
    parts=urllib.parse.urlsplit(url or '')
    if (parts.scheme!='https' or parts.hostname not in {'soundcloud.com','www.soundcloud.com','m.soundcloud.com','on.soundcloud.com','api.soundcloud.com','api-v2.soundcloud.com'}
            or parts.username or parts.password or parts.port or not parts.path.strip('/')):
        raise ValueError('Paste a public SoundCloud track or playlist link.')
    return urllib.parse.urlunsplit((parts.scheme,parts.netloc,parts.path,'',''))


class SoundCloudWorker(QThread):
    done=Signal(str,list)
    failed=Signal(str)

    def __init__(self,url):
        super().__init__()
        self.url=url

    def run(self):
        try:
            from yt_dlp import YoutubeDL
            with YoutubeDL({**ydl_options(),'extract_flat':'in_playlist','noplaylist':False,
                            'skip_download':True,'ignoreerrors':True}) as client:
                info=client.extract_info(sound_url(self.url),download=False) or {}
                tracks={}
                for raw in info.get('entries',[info]):
                    if not raw:
                        continue
                    source=raw.get('webpage_url') or raw.get('url')
                    try:
                        url=sound_url(source)
                    except ValueError:
                        continue
                    data=raw
                    if not data.get('title') or not data.get('id'):
                        data=client.extract_info(url,download=False) or {}
                    sid=str(data.get('id',''))
                    if not sid.isdigit():
                        continue
                    key='sc_'+sid
                    title,artist=metadata.clean(data.get('track') or data.get('title'),data.get('artist'))
                    track=StreamTrack(id=key,key=key,title=title or 'Untitled',
                        channel=artist or data.get('uploader') or '',duration=data.get('duration'),
                        url=sound_url(data.get('webpage_url') or url),art_url=data.get('thumbnail') or '')
                    tracks[key]=track_entry(track)
                if not tracks:
                    raise ValueError('No playable public SoundCloud tracks found.')
                self.done.emit(info.get('title') or 'SoundCloud',list(tracks.values()))
        except Exception as exc:
            self.failed.emit(_clean(exc))


class RemoteArt(QThread):
    got=Signal(object)
    def __init__(self, tracks):
        super().__init__()
        self.tracks=tracks
    def run(self):
        for t in self.tracks:
            if self.isInterruptionRequested():
                return
            if t.art_url and not cover_path(t).exists() and save_preview(t,metadata.get_art(t.art_url)):
                self.got.emit(t)


class DownloadWorker(QThread):
    """Downloads one song into the library. If `video_id` is missing (imported Spotify songs) it
    is found first with a search. `name` gives the file a clean 'Artist - Title' name."""

    def __init__(self, video_id, kind, query=None, name=None, artist=None, title=None):
        super().__init__()
        self.video_id, self.kind, self.query = video_id, kind, query
        self.name, self.artist, self.title = name, artist, title
        self.meter = Meter(kind)
        self.saved_path = self.error = None
        self.track = None

    def run(self):
        try:
            from yt_dlp import YoutubeDL
            vid = self.video_id
            self.meter.check()
            if not vid:
                self.meter.stage("Finding song…")
                with YoutubeDL({**ydl_options(), "extract_flat": True}) as ydl:
                    res = ydl.extract_info(f"ytsearch1:{self.query}", download=False)
                hits = [e for e in (res.get("entries") or []) if e and e.get("id")]
                if not hits:
                    raise RuntimeError("Couldn't find this song online.")
                vid = hits[0]["id"]
            if self.kind not in export_media.FORMATS:
                raise ValueError("Choose MP3, WAV or MP4.")
            if not ffmpeg_exe():
                raise RuntimeError("FFmpeg is missing. Restore the full Windows folder or install ffmpeg on Linux, then restart Mzeka.")
            if self.name:
                existing = local_file(f"{safe_filename(self.name)}.{self.kind}")
                if existing and existing.stat().st_size and video_id_of(existing) == vid:
                    self.saved_path = str(existing)
                    return
            self.meter.stage("Connecting…")
            # Stage outside the media listing. FFmpeg may change the extension and
            # yt-dlp's requested_downloads can refer to the pre-conversion file.
            with tempfile.TemporaryDirectory(prefix="Mzeka-", ignore_cleanup_errors=True) as folder:
                opts = {**ydl_options(), **self.meter.options(),
                        "paths": {"home": folder}, "outtmpl": "media.%(ext)s"}
                if ffmpeg_dir():
                    opts["ffmpeg_location"] = ffmpeg_dir()
                soundcloud=bool(self.track and self.track.url)
                opts.update(export_media.options(self.kind,soundcloud))
                with media_client(YoutubeDL, opts, self.meter) as ydl:
                    link=self.track.url if self.track and self.track.url else f"https://www.youtube.com/watch?v={vid}"
                    info = ydl.extract_info(link, download=True)
                self.meter.check()
                source=export_media.finish(ffmpeg_exe(),folder,self.kind,info,soundcloud,self.meter)
                self.meter.check()
                if not source.is_file() or not source.stat().st_size:
                    raise RuntimeError(f"Conversion did not produce a complete {self.kind.upper()} file.")
                self.meter.stage('Writing tags…')
                fields = metadata.tag_download(source, info, self.track, vid,
                                               cover_path(self.track) if self.track else None)
                self.meter.check()
                stem=safe_filename(fields['artist']+' - '+fields['title'])
                path = publish_download(source, stem, vid)
                if self.track:
                    self.track.id=vid
                cache_embedded_cover(path)
            self.saved_path = str(path)
        except Exception as exc:
            self.error = _clean(exc)


class DownloadQueue(QObject):
    """Search and playlists share one bounded queue. Only the GUI thread mutates it."""
    changed = Signal()
    track_done = Signal(object, str)
    track_failed = Signal(object, str)
    finished = Signal(int, int)

    def __init__(self,library=None):
        super().__init__()
        self.library=library
        self.jobs={}
        self.items = deque()
        self.active = {}
        self.status = {}
        self.total = self.ok = self.bad = 0
        self.last_error = ""
        self.has_playlist = False
        self.timer = QTimer(self)
        self.timer.setInterval(200)
        self.timer.timeout.connect(self._refresh)

    @property
    def running(self):
        return bool(self.status)

    @property
    def rate(self):
        return sum(self.status[k].rate for k in self.active)

    def summary(self):
        fields = [f"{self.ok} of {self.total} saved", f"{len(self.active)} active"]
        if self.items:
            fields.append(f"{len(self.items)} waiting")
        if self.bad:
            fields.append(f"{self.bad} failed")
        if self.rate:
            fields.append(f"{size_text(self.rate)}/s")
        return "  ·  ".join(fields)

    def pending_keys(self):
        return self.status.keys()

    def add(self, tracks, kind="mp3", search=False):
        if kind not in export_media.FORMATS:
            return 0
        if not self.running:
            self.ok = self.bad = self.total = 0
            self.last_error = ""
            self.has_playlist = False
        count=0
        pending_ids={self.jobs[key]['track'].id for key in self.status}
        for track in tracks:
            if isinstance(track, StreamTrack) and track.key not in self.status:
                if self.library and self.library.skip_download(track,kind,search):
                    continue
                if track.id and track.id in pending_ids:
                    continue
                pending_ids.add(track.id)
                self.jobs[track.key]=dict(track=track,kind=kind,search=search,state='Queued',error='')
                self.items.append((track, kind, search))
                self.status[track.key] = Status(kind)
                count += 1
        if count:
            self.has_playlist |= not search
            self.total += count
            self._fill()
        return count

    def cancel(self, key=None):
        for track,kind,search in list(self.items):
            if key is None or track.key==key:
                self.items.remove((track,kind,search))
                self.status.pop(track.key,None)
                self.jobs[track.key]['state']='Cancelled'
                self.total-=1
        if key in self.active:
            self.active[key].meter.cancelled.set()
            self.jobs[key]['state']='Cancelling'
        self._refresh()

    def retry(self,key):
        job=self.jobs[key]
        return self.add([job['track']],job['kind'],job['search'])

    def _index_complete(self,versions,ids):
        self.library.index_sources(versions,ids)
        self._checking=None
        self._fill()
        if not self.running:
            self.finished.emit(self.ok,self.bad)

    def _fill(self):
        # Verify older downloads off the GUI thread before starting a new batch.
        if self.items and self.library and self.library._by_id is None:
            if not getattr(self,'_checking',None):
                worker=self._checking=SearchPrepWorker(self.library)
                worker.setParent(self)
                worker.ready.connect(self._index_complete)
                worker.finished.connect(worker.deleteLater)
                worker.start()
            self._refresh()
            return
        while self.items and len(self.active) < TRACK_LIMIT:
            track, kind, search = self.items.popleft()
            if self.library and self.library.skip_download(track,kind,search):
                self.status.pop(track.key,None)
                self.jobs[track.key]['state']='Done'
                self.ok+=1
                continue
            worker=DownloadWorker(track.id,kind,query=track.query,artist=track.channel,title=track.title)
            self.jobs[track.key]['state']='Downloading'
            worker.track = track
            self.active[track.key] = worker
            worker.finished.connect(self._complete)
            worker.start()
        if self.active:
            if not self.timer.isActive():
                self.timer.start()
        else:
            self.timer.stop()
        self._refresh()

    def _refresh(self):
        for key, worker in self.active.items():
            self.status[key] = worker.meter.view
        self.changed.emit()

    def _complete(self):
        worker = self.sender()
        track = worker.track
        self.active.pop(track.key)
        self.status.pop(track.key)
        job=self.jobs[track.key]
        if not worker.saved_path and worker.meter.cancelled.is_set():
            job['state']='Cancelled'
            self.total-=1
        elif worker.saved_path:
            job['state']='Done'
            self.ok += 1
            self.track_done.emit(worker, worker.saved_path)
        else:
            self.bad += 1
            reason = worker.error or "Transfer interrupted."
            job.update(state='Failed',error=reason)
            self.last_error = f"{track.title} — {reason}"
            self.track_failed.emit(track, reason)
        worker.deleteLater()
        self._fill()
        if not self.running:
            self.finished.emit(self.ok, self.bad)


# ---- YouTube streaming ----------------------------------------------------------------------
def purge_stream_cache():
    """Delete streamed-song temp files older than STREAM_KEEP_DAYS."""
    if not STREAM_DIR.exists():
        return
    limit = time.time() - STREAM_KEEP_DAYS * 86400
    for f in STREAM_DIR.iterdir():
        try:
            if f.stat().st_mtime < limit:
                f.unlink()
        except OSError:
            pass


class StreamWorker(QThread):
    """Finds the playable audio of a YouTube song.

    mode "url":  asks yt-dlp for the direct audio link (fast start, nothing is saved).
    mode "file": downloads the audio into the temporary stream cache (slower but safest)."""
    art_ready = Signal(object)
    ready = Signal(str)          # direct URL or path of the cached file
    failed = Signal(str)

    def __init__(self, track, mode):
        super().__init__()
        self.track, self.mode = track, mode

    def run(self):
        try:
            from yt_dlp import YoutubeDL
            t = self.track
            base = ydl_options()
            if not t.id:                                      # imported song: find it on YouTube first
                with YoutubeDL({**base, "extract_flat": True}) as ydl:
                    res = ydl.extract_info(f"ytsearch1:{t.query}", download=False)
                hits = [e for e in (res.get("entries") or []) if e and e.get("id")]
                if not hits:
                    raise RuntimeError("Couldn't find this song on YouTube.")
                t.id = hits[0]["id"]
            cached = [f for f in STREAM_DIR.glob(f"{t.id}.*")
                      if f.suffix in (".m4a", ".webm", ".mp3", ".opus", ".mp4")] if STREAM_DIR.exists() else []
            if cached:
                self.ready.emit(str(cached[0]))
                return
            link = t.url or f"https://www.youtube.com/watch?v={t.id}"
            fmt = "bestaudio/best"
            if self.mode == "url":
                with YoutubeDL({**base, "format": fmt}) as ydl:
                    info = ydl.extract_info(link, download=False)
                src = info.get("url") or info["requested_formats"][0]["url"]
            else:
                STREAM_DIR.mkdir(parents=True, exist_ok=True)
                with YoutubeDL({**base, "format": fmt, "outtmpl": str(STREAM_DIR / (t.id+".%(ext)s"))}) as ydl:
                    info = ydl.extract_info(link, download=True)
                src = info["requested_downloads"][0]["filepath"]
            self.ready.emit(src)                              # start playing first ...
            if QImageReader(str(cover_path(t))).size().width() < 720:
                if t.url:
                    data=metadata.get_art(info.get('thumbnail') or t.art_url)
                    good=save_preview(t,data)
                else:
                    good=fetch_cover(t.id, cover_path(t))
                if good:
                    self.art_ready.emit(t)
        except Exception as exc:
            self.failed.emit(_clean(exc))


# ---- Lyrics (LRCLIB: free, no account) ----------------------------------------------------------
_LRC = re.compile(r"\[(\d+):(\d+(?:\.\d+)?)\]")
_NOISE = re.compile(r"[\(\[][^)\]]*(official|officiel|clip|video|audio|lyrics?|visuali[sz]er|hd|4k|remaster\w*|"
                    r"live|explicit)[^)\]]*[\)\]]", re.I)


def clean_title(title):
    t = _NOISE.sub("", title)
    t = re.sub(r"\s+(ft\.?|feat\.?|featuring)\s.*$", "", t, flags=re.I)
    t = re.sub(r"\s*\|.*$", "", t)
    return re.sub(r"\s+", " ", t).strip(" -–")


def clean_artist(artist):
    a = re.sub(r"\s*-\s*topic$|vevo$|\s+official$|\s+officiel$", "", artist or "", flags=re.I)
    return a.split(",")[0].strip()


def parse_lrc(text):
    """'[01:23.45] words' lines -> sorted [[ms, words], ...]"""
    out = []
    for line in text.splitlines():
        words = _LRC.sub("", line).strip()
        for m, s in _LRC.findall(line):
            out.append([int((int(m) * 60 + float(s)) * 1000), words])
    out.sort()
    return out


def usable_lyrics(data):
    """Only enable the panel for actual text, not blank time codes or an error."""
    if not isinstance(data, dict) or data.get("error") or data.get("instrumental"):
        return False
    def words(line):
        return (isinstance(line, str) and bool(line.strip()) and
                line.strip().casefold() not in {"instrumental", "[instrumental]", "(instrumental)", "♪", "♫"})
    rows = data.get("synced")
    if rows:
        return (isinstance(rows, (list, tuple))
                and all(isinstance(row, (list, tuple)) and len(row) == 2
                        and isinstance(row[0], int) and isinstance(row[1], str) for row in rows)
                and any(words(line) for _, line in rows))
    return words(data.get("plain"))


def lyric_data(timed="", plain=""):
    rows = parse_lrc(timed) if isinstance(timed, str) and timed else []
    data = {"synced": rows, "plain": None}
    if rows and usable_lyrics(data):
        return data
    return {"synced": None, "plain": plain.strip() if isinstance(plain, str) else ""}


def file_lyrics(path):
    if not path:
        return None
    try:
        sidecar = path.with_suffix(".lrc")
        if sidecar.stat().st_size < 2_000_000:
            text = sidecar.read_text(encoding="utf-8-sig")
            # Untimed LRC text is also readable. Ignore timestamp-only or metadata-only files.
            plain = "\n".join(line for line in text.splitlines()
                              if not re.match(r"^\s*\[.*?\]", line))
            data = lyric_data(text, plain)
            if usable_lyrics(data):
                return data
    except (OSError, UnicodeError):
        pass
    if mutagen:
        try:
            song = mutagen.File(path)
            for name, value in (song.tags or {}).items():
                if str(name).split(":")[0].casefold() not in ("uslt", "lyrics", "©lyr", "unsyncedlyrics"):
                    continue
                text = value[0] if isinstance(value, list) and value else getattr(value, "text", value)
                if isinstance(text, str):
                    data = lyric_data(text, "" if _LRC.search(text) else text)
                    if usable_lyrics(data):
                        return data
        except Exception:
            pass
    return None


def fetch_lyrics(title, artist, duration):
    # Search uploads often include the artist in the video title as well as the channel.
    t, a = clean_title(title), clean_artist(artist)
    parts = re.split(r"\s+[-–—]\s+", t, maxsplit=1)
    if len(parts) == 2 and (not a or search_text(parts[0]) == search_text(a)):
        a, t = parts
    if not t:
        return {}
    attempts = ([{"track_name": t, "artist_name": a}] if a else [])
    attempts.append({"q": f"{a} {t}".strip()} if a else {"track_name": t})
    for params in attempts:
        req = urllib.request.Request("https://lrclib.net/api/search?" + urllib.parse.urlencode(params),
                                     headers={"User-Agent": "Mzeka/" + APP_VERSION})
        with urllib.request.urlopen(req, timeout=8) as r:
            items = json.loads(r.read().decode("utf-8"))
        matches = []
        for item in items:
            if item.get("instrumental"):
                continue
            name = clean_title(item.get("trackName") or item.get("name") or "")
            performer = clean_artist(item.get("artistName") or "")
            if name and search_text(name) != search_text(t):
                continue
            # A shared title is insufficient to identify the song.
            if performer and a:
                expected, found = search_text(a), search_text(performer)
                if not (expected == found or found.startswith(expected+" ") or expected.startswith(found+" ")):
                    continue
            data = lyric_data(item.get("syncedLyrics"), item.get("plainLyrics"))
            if not usable_lyrics(data):
                continue
            delta = abs(item["duration"] - duration) if duration and item.get("duration") else 0
            matches.append(((delta > 6, not data["synced"], delta), data))
        if matches:
            return min(matches, key=lambda pair: pair[0])[1]
    return {}


class LyricsWorker(QThread):
    ready = Signal(str, dict)

    def __init__(self, key, title, artist, duration, local_path=None):
        super().__init__()
        self.key, self.title, self.artist, self.duration = key, title, artist, duration
        self.local_path = local_path

    def run(self):
        cache = LYRICS_DIR / f"{self.key}.json"
        data = file_lyrics(self.local_path)
        if not usable_lyrics(data):
            try:
                data = json.loads(cache.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                data = None
        if not usable_lyrics(data):
            try:
                data = fetch_lyrics(self.title, self.artist, self.duration)
            except Exception as exc:
                self.ready.emit(self.key, {"error": _clean(exc)})
                return
            if usable_lyrics(data):
                try:
                    LYRICS_DIR.mkdir(parents=True, exist_ok=True)
                    cache.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
                except OSError:
                    pass  # A read-only cache should not suppress a successful lookup.
        self.ready.emit(self.key, data if usable_lyrics(data) else {})



# ---- Search suggestions (autocomplete while typing) --------------------------------------------
class SuggestWorker(QThread):
    done = Signal(int, list)          # request number, suggestions

    def __init__(self, seq, query):
        super().__init__()
        self.seq, self.query = seq, query

    def run(self):
        try:
            url = "https://suggestqueries.google.com/complete/search?" + urllib.parse.urlencode(
                {"client": "firefox", "ds": "yt", "q": self.query})
            with urllib.request.urlopen(urllib.request.Request(url, headers=_UA), timeout=6) as r:
                data = json.loads(r.read().decode("utf-8", "replace"))
            items = [s for s in data[1] if isinstance(s, str) and s.lower() != self.query.lower()][:8]
        except Exception:
            items = []
        self.done.emit(self.seq, items)


# ---- Spotify import (reads the public embed page: no account, no API key) ------------------------
_SPOTIFY = re.compile(r"(playlist|album|track)[/:]([A-Za-z0-9]{22})")


def _walk(node):
    if isinstance(node, dict):
        yield node
        for v in node.values():
            yield from _walk(v)
    elif isinstance(node, list):
        for v in node:
            yield from _walk(v)


def _text(s):
    return re.sub(r"\s+", " ", (s or "").replace("\xa0", " ")).strip()


def fetch_spotify(link):
    """-> (playlist name, [entry, ...]) for a Spotify playlist / album / track link."""
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                             "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
               "Accept-Language": "en-US,en;q=0.9"}
    link = link.strip()
    if "spotify.link" in link or "spotify.app.link" in link:       # short share links redirect
        with urllib.request.urlopen(urllib.request.Request(link, headers=headers), timeout=15) as r:
            link = r.geturl()
    m = _SPOTIFY.search(link)
    if not m:
        raise ValueError("That doesn't look like a Spotify playlist link.")
    kind, sid = m.groups()
    req = urllib.request.Request(f"https://open.spotify.com/embed/{kind}/{sid}", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            html = r.read().decode("utf-8", "replace")
    except Exception:
        raise RuntimeError("Couldn't open that Spotify page. Is the playlist public?")
    blob = re.search(r'<script[^>]*id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if not blob:
        raise RuntimeError("Spotify changed its page format, so this link can't be read right now.")
    data = json.loads(blob.group(1))
    entity = next((d for d in _walk(data) if isinstance(d.get("trackList"), list)), None)
    rows = []
    if entity:
        for it in entity["trackList"]:
            title = _text(it.get("title") or it.get("name"))
            artist = _text(it.get("subtitle")) or ", ".join(
                _text(a.get("name")) for a in it.get("artists", []) if isinstance(a, dict))
            if title:
                rows.append((title, artist, it.get("duration") or it.get("durationMs") or 0, it.get("uri")))
    else:                                                          # a single track link
        one = next((d for d in _walk(data) if d.get("type") == "track" and d.get("name")), None)
        if one:
            artist = ", ".join(_text(a.get("name")) for a in one.get("artists", []) if isinstance(a, dict))
            rows.append((_text(one["name"]), artist, one.get("duration") or 0, one.get("uri")))
        entity = one
    if not rows:
        raise RuntimeError("No songs found. Private playlists can't be imported.")
    name = _text((entity or {}).get("name") or (entity or {}).get("title")) or f"Spotify {kind}"
    entries = []
    for i, (title, artist, dur, uri) in enumerate(rows):
        secs = round(dur / 1000) if dur and dur > 1000 else dur or None
        entries.append({"key": uri or f"spotify:{sid}:{i}", "title": title, "artist": artist,
                        "id": None, "duration": secs})
    return name, entries


class SpotifyWorker(QThread):
    done = Signal(str, list)
    failed = Signal(str)

    def __init__(self, link):
        super().__init__()
        self.link = link

    def run(self):
        try:
            name, entries = fetch_spotify(self.link)
            self.done.emit(name, entries)
        except Exception as exc:
            self.failed.emit(_clean(exc))

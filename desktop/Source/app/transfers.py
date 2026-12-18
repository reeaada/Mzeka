"""Bounded media transfer acceleration and lightweight, per-stream progress."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from math import ceil, isfinite
from pathlib import Path
from threading import Event, Lock
from time import monotonic

TRACK_LIMIT = 3
CONNECTIONS = 6
BLOCK = 256 * 1024
MIB = 1024 * 1024


def size_text(value):
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1000 or unit == "TB":
            digits = 0 if unit == "B" or value >= 100 else 1 if value >= 10 else 2
            return f"{value:.{digits}f} {unit}"
        value /= 1000


def clock(seconds):
    minutes, seconds = divmod(ceil(seconds), 60)
    if minutes >= 60:
        return f"{minutes // 60}:{minutes % 60:02d}:{seconds:02d}"
    return f"{minutes}:{seconds:02d}"


@dataclass(frozen=True)
class Status:
    kind: str
    stage: str = "Queued"
    received: int = 0
    total: int = 0
    estimated: bool = False
    speed: float = 0
    eta: float | None = None
    updated: float = field(default_factory=monotonic)

    @property
    def percent(self):
        if self.total:
            return min(100, int(100 * self.received / self.total))

    @property
    def rate(self):
        return self.speed if monotonic() - self.updated < 4 else 0

    def line(self, *, heading=True):
        parts = [self.kind.upper()] if heading else []
        if self.stage != "Downloading" or not (self.received or self.total):
            parts.append(self.stage)
        if self.total:
            approx = "~" if self.estimated else ""
            parts.extend([f"{approx}{self.percent}%",
                          f"{size_text(self.received)} / {approx}{size_text(self.total)}"])
        elif self.received:
            parts.append(size_text(self.received))
        if self.rate:
            parts.append(f"{size_text(self.rate)}/s")
        if self.eta and self.eta > 0 and monotonic() - self.updated < 4:
            parts.append(f"{clock(self.eta)} left")
        return "  ·  ".join(parts)


class Meter:
    """Read immutable snapshots on the UI timer, never queue one Qt event per packet."""
    def __init__(self, kind):
        self.kind = kind
        self.cancelled = Event()
        self.view = Status(kind, "Connecting…")

    def check(self):
        if self.cancelled.is_set():
            raise InterruptedError("Cancelled")

    def stage(self, name):
        self.check()
        self.view = Status(self.kind, name)

    def postprocessor(self, data):
        self.check()
        if data.get("status") != "started":
            return
        name = data.get("postprocessor", "").removeprefix("FFmpeg")
        stage = {"ExtractAudio": "Converting to MP3…", "Merger": "Merging video and audio…",
                 "VideoRemuxer": "Preparing MP4…", "Metadata": "Writing tags…",
                 "MoveFiles": "Saving…"}.get(name)
        if stage:
            self.stage(stage)

    def progress(self, data):
        self.check()
        if data.get("status") == "finished":
            self.stage("Transfer complete")
            return
        if data.get("status") != "downloading":
            return
        info = data.get("info_dict") or {}
        title = "Downloading"
        if self.kind == "mp4":
            if info.get("vcodec") == "none":
                title = "Audio"
            elif info.get("acodec") == "none":
                title = "Video"
        total = data.get("total_bytes") or data.get("total_bytes_estimate") or 0
        received = data.get("downloaded_bytes") or 0
        estimated = not data.get("total_bytes") and bool(total)
        if received > total:
            total = 0
        speed = data.get("speed") or 0
        if not isfinite(speed) or speed < 0:
            speed = 0
        eta = data.get("eta")
        if eta is None and total and speed:
            eta = (total - received) / speed
        if eta is not None and not isfinite(eta):
            eta = None
        self.view = Status(self.kind, title, received, total, estimated, speed, eta)

    def options(self):
        return {"progress_hooks": [self.progress], "postprocessor_hooks": [self.postprocessor],
                "concurrent_fragment_downloads": CONNECTIONS, "buffersize": BLOCK,
                "ratelimit": None, "skip_unavailable_fragments": False}


def _eligible(name, info):
    return (isinstance(name, str) and name != "-" and info.get("protocol") in ("http", "https")
            and info.get("url", "").startswith(("https://", "http://"))
            and isinstance(info.get("filesize"), int) and info["filesize"] >= 2 * MIB
            and not any(info.get(key) for key in ("is_live", "fragments", "has_drm",
                                                   "requested_formats", "section_start", "section_end"))
            and not any(k.lower() == "range" for k in info.get("http_headers") or {})
            and not Path(name).exists())


def _parallel(client, name, info, meter):
    """Only combine validated ranges of the same resource in the private staging folder."""
    from yt_dlp.networking import Request
    total = info["filesize"]
    limit = (info.get("downloader_options") or {}).get("http_chunk_size") or 8 * MIB
    # Avoid a large number of TLS handshakes on small songs.
    workers=min(CONNECTIONS,max(2,ceil(total/MIB)))
    piece=min(ceil(total/workers),8*MIB,limit)
    if piece < 256 * 1024:
        return False
    target = Path(name)
    part = target.with_name(target.name + ".ranges")
    headers = dict(info.get("http_headers") or {})
    headers["Accept-Encoding"] = "identity"
    stop, lock = Event(), Lock()
    spans = iter(range(piece, total, piece))
    received = previous = 0
    started = last = monotonic()
    speed = 0

    def open_span(start):
        end = min(start + piece, total) - 1
        req = Request(info["url"], headers={**headers, "Range": f"bytes={start}-{end}"})
        res = client.urlopen(req)
        try:
            if (res.status != 206 or res.headers.get("Content-Range") != f"bytes {start}-{end}/{total}"
                    or res.headers.get("Content-Encoding", "identity").lower() != "identity"
                    or int(res.headers.get("Content-Length", end - start + 1)) != end - start + 1
                    or res.headers.get("Content-Type", "").lower().startswith(("text/", "application/json"))):
                raise ValueError("Unexpected range response")
            return res
        except Exception:
            res.close()
            raise

    def record(count):
        nonlocal received, previous, last, speed
        with lock:
            received += count
            now = monotonic()
            if now - last >= 0.25 or received == total:
                sample = (received - previous) / max(0.001, now - last)
                speed = .65 * speed + .35 * sample if speed else sample
                last, previous = now, received
            if received == count or last == now:
                meter.progress(dict(status="downloading", info_dict=info,
                                    downloaded_bytes=received, total_bytes=total, speed=speed))

    def read_spans(first=None):
        try:
            with part.open("r+b") as out:
                while not stop.is_set():
                    if first is not None:
                        start, res, first = 0, first, None
                    else:
                        with lock:
                            start = next(spans, None)
                        if start is None:
                            break
                        res = open_span(start)
                    with res:
                        if res.headers.get(key) != validator:
                            raise ValueError("Source changed")
                        out.seek(start)
                        remaining = min(piece, total - start)
                        while remaining and not stop.is_set():
                            meter.check()
                            block = res.read(min(BLOCK, remaining))
                            if not block or len(block) > remaining:
                                raise OSError("Incomplete range")
                            out.write(block)
                            remaining -= len(block)
                            record(len(block))
        except Exception:
            stop.set()
            raise

    try:
        # The first request is useful data. Don't fan out on an ordinary 200 response.
        with open_span(0) as first:
            key = "ETag"
            validator = first.headers.get(key)
            if not validator or validator.startswith("W/"):
                key = "Last-Modified"
                validator = first.headers.get(key)
            if not validator:
                return False
            headers["If-Range"] = validator
            with part.open("xb") as output:
                output.truncate(total)
            with ThreadPoolExecutor(max_workers=workers - 1) as pool:
                tasks = [pool.submit(read_spans) for _ in range(workers - 1)]
                read_spans(first)
                for job in tasks:
                    job.result()
        meter.check()
        if received != total or part.stat().st_size != total:
            return False
        part.replace(target)
        meter.stage("Transfer complete")
        return True
    finally:
        part.unlink(missing_ok=True)


def media_client(base, options, meter):
    """Keep extraction, authentication, manifests, retries and conversion in yt-dlp."""
    class MediaDL(base):
        def dl(self, name, info, subtitle=False, test=False):
            if not subtitle and not test and _eligible(name, info):
                try:
                    if _parallel(self, name, info, meter):
                        return True, True
                except InterruptedError:
                    raise
                except Exception:
                    # Unsupported range, transport failure or changed media. Restart cleanly.
                    meter.stage("Connecting…")
            meter.check()
            return super().dl(name, info, subtitle=subtitle, test=test)

    return MediaDL(options)

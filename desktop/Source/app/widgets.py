"""Shared artwork, playback controls and list widgets."""
from collections import OrderedDict
import bisect

from PySide6.QtCore import QTimer, QEasingCurve, QPoint, QPointF, QPropertyAnimation, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QAction, QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPixmap
from PySide6.QtMultimedia import QMediaDevices
from PySide6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QLabel, QMenu, QPushButton, QScrollArea,
                               QSizePolicy, QSlider, QStackedWidget, QStyle, QToolButton, QVBoxLayout,
                               QWidget)

from . import theme as T
from .core import StreamTrack, cover_path, fmt_secs


# ---- Small helpers ---------------------------------------------------------------------
def label(text="", name=None, align=None, wrap=False, spacing=None):
    lb = QLabel(text)
    if name:
        lb.setObjectName(name)
    if align:
        lb.setAlignment(align)
    lb.setWordWrap(wrap)
    if spacing:                      # letter-spacing for the small uppercase captions
        f = lb.font()
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, spacing)
        lb.setFont(f)
    return lb


def pill(text, name, slot=None, height=36):
    b = QPushButton(text)
    b.setObjectName(name)
    b.setFixedHeight(height)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    if slot:
        b.clicked.connect(lambda: slot())
    return b


def act(menu, text, slot):
    a = QAction(text, menu)
    a.triggered.connect(lambda: slot())
    menu.addAction(a)
    return a


# ---- Covers ----------------------------------------------------------------------------
def make_cover(seed, size):
    """Mzeka red for a track with no supplied cover."""
    pm = QPixmap(size, size)
    pm.fill(QColor(T.ACCENT))
    return pm


def rounded_rect(pix, width, height, radius):
    """Center-crop a pixmap to width x height with rounded corners (drawn at 2x for sharpness)."""
    pw, ph = width * 2, height * 2
    pix = pix.scaled(pw, ph, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                     Qt.TransformationMode.SmoothTransformation)
    out = QPixmap(pw, ph)
    out.fill(Qt.GlobalColor.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    path = QPainterPath()
    path.addRoundedRect(0, 0, pw, ph, radius * 2, radius * 2)
    p.setClipPath(path)
    p.drawPixmap((pw - pix.width()) // 2, (ph - pix.height()) // 2, pix)
    p.end()
    out.setDevicePixelRatio(2)
    return out


class ArtworkCache:
    """Bound the extra memory held by off-screen art, including large playlist tiles."""
    LIMIT = 24 * 1024 * 1024

    def __init__(self):
        self.images = OrderedDict()
        self.bytes = 0

    def __contains__(self, key):
        return key in self.images

    def __getitem__(self, key):
        self.images.move_to_end(key)
        return self.images[key][0]

    def __setitem__(self, key, pixmap):
        size = pixmap.width() * pixmap.height() * 4
        if key in self.images:
            self.bytes -= self.images.pop(key)[1]
        self.images[key] = (pixmap, size)
        self.bytes += size
        while len(self.images) > 1 and (self.bytes > self.LIMIT or len(self.images) > 512):
            self.bytes -= self.images.popitem(last=False)[1][1]


_cover_cache = ArtworkCache()


def stamp(path):
    try:
        return path.stat().st_mtime_ns
    except OSError:
        return None


def cover(path, size, radius=0):
    """Cache the displayed size and share one placeholder for missing artwork."""
    cp = cover_path(path)
    version = stamp(cp)
    thumb = getattr(path, "thumb", None)
    if version is None and not thumb:
        return blank_cover(size, radius)
    key = ("track", str(path), version, hash(thumb) if thumb else None, size, radius)
    if key not in _cover_cache:
        pm = QPixmap(str(cp)) if version is not None else QPixmap()
        if pm.isNull() and thumb:
            pm.loadFromData(thumb)
        if pm.isNull():
            return blank_cover(size, radius)
        _cover_cache[key] = rounded_rect(pm, size, size, radius)
    return _cover_cache[key]


def blank_cover(size, radius=0):
    """Generated art shown while nothing is playing."""
    key = ("blank", size, radius)
    if key not in _cover_cache:
        _cover_cache[key] = rounded_rect(make_cover("mzeeeka", size * 2), size, size, radius)
    return _cover_cache[key]


def cover_raw(path, size=640):
    """Un-rounded cover pixmap of a song (saved cover, search thumbnail, or generated art)."""
    cp = cover_path(path)
    pm = QPixmap(str(cp)) if cp.exists() else QPixmap()
    thumb = getattr(path, "thumb", None)
    if pm.isNull() and thumb:
        pm.loadFromData(thumb)
    if pm.isNull():
        pm = make_cover(path.stem, size)
    return pm


def playlist_cover(playlists, name, tracks, size, radius=0):
    """Playlist picture: the user's image, else a 2x2 mosaic of its songs, else one song's cover."""
    custom = playlists.cover_for(name)
    sources = () if custom else tuple((str(t), stamp(cover_path(t)), hash(getattr(t, "thumb", None)))
                                      for t in tracks[:4])
    key = ("pl", name, (str(custom), stamp(custom)) if custom else None, sources, size, radius)
    if key not in _cover_cache:
        px = size * 2
        if custom:
            pm = QPixmap(str(custom))
        elif not any(ver is not None for _, ver, _ in sources) and not any(getattr(t,"thumb",None) for t in tracks[:4]):
            pm = QPixmap(px, px)
            pm.fill(QColor("#cdcacb"))
        elif len(tracks) >= 4:
            pm = QPixmap(px, px)
            pm.fill(QColor(T.RAISED))
            p = QPainter(pm)
            half = px // 2
            for i, t in enumerate(tracks[:4]):
                tile = cover_raw(t, 320).scaled(half, half, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                                Qt.TransformationMode.SmoothTransformation)
                p.drawPixmap((i % 2) * half, (i // 2) * half, half, half, tile,
                             (tile.width() - half) // 2, (tile.height() - half) // 2, half, half)
            p.end()
        elif tracks:
            pm = cover_raw(tracks[0])
        else:
            pm = make_cover(name, px)
        _cover_cache[key] = rounded_rect(pm, size, size, radius)
    return _cover_cache[key]


# ---- Backgrounds + decorative type -------------------------------------------------------
class Backdrop(QWidget):
    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(T.BG))


class ElideLabel(QLabel):
    """Single-line label that ends with an ellipsis instead of overflowing."""

    def __init__(self, text="", name=None):
        super().__init__()
        if name:
            self.setObjectName(name)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.set_full_text(text)

    def set_full_text(self, text):
        self.setTextFormat(Qt.TextFormat.PlainText)
        self._full = text
        self.setToolTip(text)
        self._elide()

    def minimumSizeHint(self):                      # may shrink to nothing; the text just gets cut with …
        return QSize(10, super().minimumSizeHint().height())

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._elide()

    def _elide(self):
        self.setText(self.fontMetrics().elidedText(self._full, Qt.TextElideMode.ElideRight,
                                                   max(self.width(), 10)))


class Clickable(QFrame):
    clicked = Signal()

    def __init__(self):
        super().__init__()
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()


class CoverPicker(QWidget):
    """Playlist picture. Hover shows 'Change cover'; click to pick an image, right-click for more."""
    clicked = Signal()
    menu_requested = Signal(object)

    def __init__(self, size=128, radius=18):
        super().__init__()
        self.radius, self.pm, self.hover = radius, None, False
        self.set_size(size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Change cover")

    def set_size(self, size):
        self.setFixedSize(size, size)
        self.update()

    def set_pixmap(self, pm):
        self.pm = pm
        self.update()

    def enterEvent(self, e):
        self.hover = True
        self.update()

    def leaveEvent(self, e):
        self.hover = False
        self.update()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()

    def contextMenuEvent(self, e):
        self.menu_requested.emit(e.globalPos())

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.pm:
            p.drawPixmap(0, 0, self.pm)
        if self.hover:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(0, 0, 0, 150))
            p.drawRoundedRect(QRectF(self.rect()), self.radius, self.radius)
            T.icon("image", "#ffffff", 26).paint(p, self.width() // 2 - 13, self.height() // 2 - 24, 26, 26)
            f = QFont()
            f.setFamilies(T.FONT_FAMILIES)
            f.setPixelSize(11)
            f.setWeight(QFont.Weight.DemiBold)
            f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.4)
            p.setFont(f)
            p.setPen(QColor("#ffffff"))
            p.drawText(QRectF(0, self.height() // 2 + 8, self.width(), 18), Qt.AlignmentFlag.AlignHCenter, "CHANGE COVER")


class ClickSlider(QSlider):
    """Horizontal slider that jumps to wherever you click."""

    def __init__(self):
        super().__init__(Qt.Orientation.Horizontal)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.setValue(QStyle.sliderValueFromPosition(
                self.minimum(), self.maximum(), int(e.position().x()), self.width()))
        super().mousePressEvent(e)


class RowList(QScrollArea):
    """Vertical scrolling list of row widgets."""

    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget()
        self.lay = QVBoxLayout(body)
        self.lay.setContentsMargins(0, 0, 0, 16)
        self.lay.setSpacing(0)
        self.lay.addStretch(1)
        self.setWidget(body)

    def clear(self):
        while self.lay.count() > 1:
            w = self.lay.takeAt(0).widget()
            if w:
                w.hide()
                w.setParent(None)      # vanish now; deleteLater alone leaves a ghost for one frame
                w.deleteLater()

    def add(self, widget):
        self.lay.insertWidget(self.lay.count() - 1, widget)


class WindowedRows(QScrollArea):
    """Keep real, interactive rows only around the viewport, with native scrolling."""
    BUFFER = 3

    def __init__(self, height, create, right=0, bottom=16, reuse=None):
        super().__init__()
        self.row_height, self.make_row = height, create
        self.right, self.bottom = right, bottom
        self.count = 0
        self.live = {}
        self.reuse = reuse
        self._pool = []
        self._laying_out = False
        self._retry = QTimer(self)
        self._retry.setSingleShot(True)
        self._retry.timeout.connect(self.populate)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setWidgetResizable(True)
        self.canvas = QWidget()
        self.canvas.setFixedHeight(0)
        self.setWidget(self.canvas)
        self.verticalScrollBar().valueChanged.connect(self.populate)

    def discard(self, row):
        # Hiding a focused child can make Qt scroll to the next button.
        if row.isAncestorOf(QApplication.focusWidget()):
            self.setFocus()
        row.hide()
        if self.reuse and len(self._pool) < 32:
            self._pool.append(row)
        else:
            row.deleteLater()

    def reset(self, count, top=False):
        self._laying_out = True
        try:
            self.count = count
            old, self.live = self.live, {}
            for row in old.values():
                self.discard(row)
            self.canvas.setFixedHeight(count * self.row_height + self.bottom)
            if top:
                self.verticalScrollBar().setValue(0)
        finally:
            self._laying_out = False
        self.populate()

    def showEvent(self, event):
        super().showEvent(event)
        self.populate()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.populate()

    def populate(self):
        if not self.isVisible():
            return
        if self._laying_out:
            self._retry.start(0)
            return
        self._laying_out = True
        try:
            self._layout_rows()
        finally:
            self._laying_out = False

    def _layout_rows(self):
        step = self.row_height
        y = self.verticalScrollBar().value()
        start = max(0, y // step - self.BUFFER)
        stop = min(self.count, (y + self.viewport().height() + step - 1) // step + self.BUFFER)
        for index in list(self.live):
            if not start <= index < stop:
                self.discard(self.live.pop(index))
        width = max(1, self.viewport().width() - self.right)
        for index in range(start, stop):
            row = self.live.get(index)
            if row is None:
                if self._pool:
                    row = self._pool.pop()
                    self.reuse(row, index)
                else:
                    row = self.make_row(index)
                    row.setParent(self.canvas)
                self.live[index] = row
                row.setGeometry(0, index * step, width, step)
                row.show()
            elif row.width() != width:
                row.resize(width, step)

    def reveal(self, index):
        if not self.isVisible() or not 0 <= index < self.count:
            return
        bar = self.verticalScrollBar()
        top = index * self.row_height
        bottom = top + self.row_height
        height = self.viewport().height()
        margin = max(0, min(12, (height - self.row_height) // 2))
        if top < bar.value() + margin:
            bar.setValue(top - margin)
        elif bottom > bar.value() + height - margin:
            bar.setValue(bottom - height + margin)
        self.populate()


class EmptyState(QWidget):
    def __init__(self, title="", text=""):
        super().__init__()
        v = QVBoxLayout(self)
        v.addStretch(2)
        self.t = label(title, "emptyTitle", Qt.AlignmentFlag.AlignCenter)
        self.m = label(text, "empty", Qt.AlignmentFlag.AlignCenter, wrap=True)
        self.m.setMaximumWidth(440)
        v.addWidget(self.t)
        v.addWidget(self.m, 0, Qt.AlignmentFlag.AlignHCenter)
        v.addStretch(3)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.m.setFixedWidth(max(120, min(440, self.width() - 40)))

    def set(self, title, text):
        self.t.setText(title)
        self.m.setText(text)


# ---- Song rows -------------------------------------------------------------------------------
class DownloadBadge(QLabel):
    """A fixed location for the offline icon keeps song durations aligned."""
    def __init__(self, library, track, size=17, cached_only=True):
        super().__init__()
        self.library, self.track, self.side = library, track, size
        self.cached_only = cached_only
        self.setFixedSize(size + 3, size + 3)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._path = None
        self.refresh()
        library.changed.connect(self.refresh)

    def refresh(self):
        path = self.library.saved_path(self.track, cached_only=self.cached_only)
        if path == self._path:
            return
        self._path = path
        if path:
            self.setPixmap(T.icon("downloaded", T.ACCENT_TEXT, self.side).pixmap(self.side, self.side))
        else:
            self.clear()
        self.setAccessibleName("Downloaded" if path else "")
        self.setToolTip("Downloaded · Available offline" if path else "")


class TrackRow(QFrame):
    activated = Signal()
    download = Signal(object)
    menu = Signal(object)

    def __init__(self, path, number, title, artist, seconds, library, playlist=False):
        super().__init__()
        self.path, self.number = path, number
        self.playlist = playlist
        self.playing = False
        self.setObjectName("albumRow" if playlist else "trackRow")
        self.setFixedHeight(54 if playlist else 60)
        h = QHBoxLayout(self)
        h.setContentsMargins(16, 0, 10, 0)
        h.setSpacing(16)
        self.idx = label(f"{number:02d}", "trackIdx", Qt.AlignmentFlag.AlignCenter)
        self.idx.setFixedWidth(26)
        h.addWidget(self.idx)
        art = self.art = QLabel()
        side = 40 if playlist else 48
        art.setFixedSize(side, side)
        art.setPixmap(cover(path, side, 5 if playlist else 8))
        h.addWidget(art)
        col = QVBoxLayout()
        col.setSpacing(2)
        col.addStretch(1)
        self.title = ElideLabel(title, "trackTitle")
        col.addWidget(self.title)
        self.byline = artist or "Unknown artist"
        self.artist = ElideLabel(self.byline, "trackMeta")
        col.addWidget(self.artist)
        col.addStretch(1)
        h.addLayout(col, 1)
        self.badge = DownloadBadge(library, path)
        h.addWidget(self.badge)
        from .features import Heart
        self.heart=Heart(library,path)
        h.addWidget(self.heart)
        self.fmt = label(path.suffix[1:].upper(), "trackMeta", spacing=1.2)
        h.addWidget(self.fmt)
        t = label(fmt_secs(seconds) if seconds else "–", "trackMeta",
                  Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        t.setFixedWidth(52)
        self.time = t
        h.addWidget(t)
        if playlist:
            self.download_button = QToolButton()
            self.download_button.setObjectName("songTool")
            self.download_button.setFixedSize(34, 34)
            self.download_button.setIconSize(QSize(18, 18))
            self.download_button.setIcon(T.icon("download", T.MUTED_BRIGHT, 18))
            self.download_button.setToolTip("Download track")
            self.download_button.setAccessibleName("Download track")
            self.download_button.setCursor(Qt.CursorShape.PointingHandCursor)
            self.download_button.clicked.connect(lambda: self.download.emit(self.path))
            h.addWidget(self.download_button)
            self.update_download()
        self.more = QToolButton()                      # the "three dots" menu
        self.more.setObjectName("ctl")
        self.more.setFixedSize(34, 34)
        self.more.setIconSize(QSize(18, 18))
        self.more.setIcon(T.icon("more", T.MUTED_BRIGHT, 18))
        self.more.setToolTip("More")
        self.more.setCursor(Qt.CursorShape.PointingHandCursor)
        self.more.clicked.connect(lambda: self.menu.emit(self.more.mapToGlobal(QPoint(0, self.more.height()))))
        h.addWidget(self.more)
        if playlist:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            self.idx.hide()
            self.fmt.hide()
            self.time.hide()
            self.more.setIconSize(QSize(15, 15))
            self.setToolTip(fmt_secs(seconds) if seconds else "")
            h.setContentsMargins(0, 0, 1, 0)
            h.setSpacing(10)

    def bind(self, path, number, title, artist, seconds):
        """Refresh an existing row when scrolling or filtering changes its song."""
        self.path, self.number = path, number
        self.title.set_full_text(title)
        self.byline = artist or "Unknown artist"
        self.artist.set_full_text(self.byline)
        self.refresh_art()
        self.heart.track=path
        self.heart.sync()
        self.badge.track = path
        self.badge.refresh()
        if self.playlist:
            self.update_download()
            self.setToolTip(fmt_secs(seconds) if seconds else "")
        else:
            if not self.playing:
                self.idx.setText(f"{number:02d}")
            self.fmt.setText(path.suffix[1:].upper())
            self.time.setText(fmt_secs(seconds) if seconds else "–")

    def show_transfer(self, state):
        self.download_button.setEnabled(state is None)
        message = state.line() if state else self.byline
        if self.artist._full != message:
            self.artist.set_full_text(message)

    def update_download(self):
        available = isinstance(self.path, StreamTrack) and not self.badge.library.saved_path(self.path,cached_only=True)
        self.download_button.setVisible(available)
        self.badge.setVisible(not available)

    def refresh_art(self):
        self.art.setPixmap(cover(self.path, self.art.width(), 5 if self.playlist else 8))

    def set_playing(self, on):
        if self.playing == on:
            return
        self.playing = on
        self.title.setProperty("playing", on)
        self.title.style().unpolish(self.title)
        self.title.style().polish(self.title)
        if on:
            self.idx.setPixmap(T.icon("play", T.ACCENT_TEXT, 14).pixmap(14, 14))
        else:
            self.idx.setText(f"{self.number:02d}")

    def set_compact(self, on):
        self.fmt.setVisible(not on)
        self.time.setVisible(not on)

    def mouseReleaseEvent(self, e):
        if self.playlist and e.button() == Qt.MouseButton.LeftButton:
            self.activated.emit()
        else:
            super().mouseReleaseEvent(e)

    def mouseDoubleClickEvent(self, e):
        if not self.playlist:
            self.activated.emit()

    def contextMenuEvent(self, e):
        self.menu.emit(e.globalPos())


class SeekRow(QWidget):
    """Shared elapsed time, seek line and duration for both player bars."""

    def __init__(self, engine):
        super().__init__()
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(12)
        self.now = label("0:00", "timeLbl", Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.all = label("0:00", "timeLbl", Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.now.setFixedWidth(44)
        self.all.setFixedWidth(44)
        self.wave = LineSeek(20, T.ACCENT_BRIGHT)
        h.addWidget(self.now)
        h.addWidget(self.wave, 1)
        h.addWidget(self.all)
        engine.position.connect(self._on_pos)
        self.wave.seek_requested.connect(engine.seek)
        self.wave.scrubbed.connect(lambda ms: self.now.setText(fmt_secs(ms / 1000)))

    def _on_pos(self, pos, dur):
        self.wave.set_position(pos, dur)
        if not self.wave.dragging:
            self.now.setText(fmt_secs(pos / 1000))
        self.all.setText(fmt_secs(dur / 1000))


class LineSeek(QWidget):
    """Thin seek line shared by all player views."""
    seek_requested = Signal(int)
    scrubbed = Signal(int)

    def __init__(self, height=16, fill=None):
        super().__init__()
        self.pos, self.dur, self.dragging = 0, 0, False
        self.fill = QColor(fill) if fill else QColor(255, 255, 255, 245)
        self.setMouseTracking(True)
        self.setFixedHeight(height)
        self.setMinimumWidth(40)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName("Seek")

    def set_position(self, pos, dur):
        if self.dragging and self.dur == dur:
            return
        self.dragging = False
        self.dur = max(0, dur)
        self.pos = max(0, min(pos, self.dur))
        self.update()

    def _to(self, x):
        self.pos = int(max(0., min(1., x/max(1, self.width()))) * self.dur)
        self.update()
        self.scrubbed.emit(self.pos)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.dur:
            self.dragging = True
            self._to(e.position().x())

    def mouseMoveEvent(self, e):
        if self.dragging:
            self._to(e.position().x())

    def mouseReleaseEvent(self, e):
        if self.dragging and e.button() == Qt.MouseButton.LeftButton:
            self._to(e.position().x())
            self.dragging = False
            self.seek_requested.emit(self.pos)

    def enterEvent(self, event):
        super().enterEvent(event)
        self.update()

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        prog = self.pos / self.dur if self.dur else 0
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 70))
        p.drawRoundedRect(QRectF(0, h / 2 - 2, w, 4), 2, 2)
        p.setBrush(self.fill)
        p.drawRoundedRect(QRectF(0, h / 2 - 2, w * prog, 4), 2, 2)
        if self.dragging or self.underMouse():
            p.setBrush(QColor(T.TEXT))
            p.drawEllipse(QPointF(max(5., min(w-5., w * prog)), h / 2), 5, 5)


class MiniSeek(QWidget):
    """Thin progress line with the times above it: '0:18 ... 4:08'.
    accent=True: blue line + muted times (sidebar). Otherwise white (over a cover) with remaining time."""

    def __init__(self, engine, accent=False):
        super().__init__()
        self.accent = accent
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(2)
        self.times = QWidget()
        tl = QHBoxLayout(self.times)
        tl.setContentsMargins(0, 0, 0, 0)
        name = "timeLbl" if accent else "miniTime"
        self.now = label("0:00", name)
        self.left = label("0:00" if accent else "-0:00", name, Qt.AlignmentFlag.AlignRight)
        tl.addWidget(self.now)
        tl.addStretch(1)
        tl.addWidget(self.left)
        self.wave = LineSeek(16, T.ACCENT_BRIGHT if accent else None)
        v.addWidget(self.times)
        v.addWidget(self.wave)
        engine.position.connect(self._on_pos)
        self.wave.seek_requested.connect(engine.seek)
        self.wave.scrubbed.connect(lambda ms: self.now.setText(fmt_secs(ms / 1000)))

    def _on_pos(self, pos, dur):
        self.wave.set_position(pos, dur)
        if not self.wave.dragging:
            self.now.setText(fmt_secs(pos / 1000))
        self.left.setText(fmt_secs(dur / 1000) if self.accent else "-" + fmt_secs(max(0, dur - pos) / 1000))

    def set_times_visible(self, on):
        self.times.setVisible(on)


class ControlRow(QWidget):
    """shuffle | previous | play-pause | next | repeat.
    glass=True gives the 3-button version that floats on top of a cover (mini player)."""

    def __init__(self, engine, big=False, glass=False, side=False, toggle=None):
        super().__init__()
        self.e, self.glass = engine, glass
        self.isz = 24 if big else 18 if side else 20
        if glass:
            side, play, ctl, pobj, gap = 46, 56, "glassBtn", "glassPlay", 14
        elif side:
            side, play, ctl, pobj, gap = 32, 40, "ctlSm", "playBtnSm", 4
        else:
            side, play = (48, 64) if big else (40, 44)
            ctl, pobj, gap = ("ctlBig" if big else "ctl"), ("playBtnBig" if big else "playBtn"), (18 if big else 10)
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(gap)
        self.b_shuffle = self.b_repeat = None
        if not glass:
            self.b_shuffle = self._tb("shuffle", engine.toggle_shuffle, ctl, side)
        self.b_prev = self._tb("prev", engine.prev, ctl, side)
        self.b_play = self._tb("play", toggle or engine.toggle, pobj, play)
        self.b_next = self._tb("next", engine.next, ctl, side)
        if not glass:
            self.b_repeat = self._tb("repeat", engine.cycle_repeat, ctl, side)
        for b in (self.b_shuffle, self.b_prev, self.b_play, self.b_next, self.b_repeat):
            if b:
                h.addWidget(b)
        engine.state_changed.connect(self.on_state)
        engine.modes_changed.connect(self.refresh_modes)
        self.on_state(False)
        self.refresh_modes()

    def _tb(self, name, slot, obj, box):
        b = QToolButton()
        b.setObjectName(obj)
        b.setFixedSize(box, box)
        b.setIconSize(QSize(self.isz, self.isz))
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setIcon(T.icon(name, "#ffffff", self.isz))
        b.setToolTip(name.capitalize())
        b.clicked.connect(lambda: slot())
        return b

    def set_minimal(self, on):
        """Play button only (very small mini player)."""
        for b in (self.b_shuffle, self.b_prev, self.b_next, self.b_repeat):
            if b:
                b.setVisible(not on)

    def on_state(self, playing):
        color = "#ffffff" if self.glass else "#14151a"       # dark icon on the white play button
        self.b_play.setToolTip("Pause (Space)" if playing else "Play (Space)")
        self.b_play.setIcon(T.icon("pause" if playing else "play", color, self.isz))

    def refresh_modes(self):
        if self.b_shuffle is None:
            return
        e = self.e
        self.b_shuffle.setIcon(T.icon("shuffle", T.ACCENT_TEXT if e.shuffle else T.MUTED_BRIGHT, self.isz))
        self.b_repeat.setIcon(T.icon("repeat1" if e.repeat == 2 else "repeat",
                                     T.ACCENT_TEXT if e.repeat else T.MUTED_BRIGHT, self.isz))
        self.b_shuffle.setToolTip("Shuffle: " + ("on" if e.shuffle else "off"))
        self.b_repeat.setToolTip("Repeat: " + ("off", "all", "one")[e.repeat])


class VolumeBox(QWidget):
    """Speaker button (click to choose the output device) + volume slider."""

    def __init__(self, engine, width=110):
        super().__init__()
        self.e = engine
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(6)
        self.dev = QToolButton()
        self.dev.setObjectName("ctl")
        self.dev.setFixedSize(34, 34)
        self.dev.setIconSize(QSize(18, 18))
        self.dev.setIcon(T.icon("volume", T.MUTED_BRIGHT, 18))
        self.dev.setCursor(Qt.CursorShape.PointingHandCursor)
        self.dev.setToolTip("Choose output device")
        self.dev.clicked.connect(self._device_menu)
        self.slider = ClickSlider()
        self.slider.setRange(0, 100)
        self.slider.setValue(engine.volume)
        self.slider.setFixedWidth(width)
        self.slider.valueChanged.connect(engine.set_volume)
        engine.volume_changed.connect(self._sync)
        h.addWidget(self.dev)
        h.addWidget(self.slider)

    def _sync(self, v):
        if self.slider.value() != v:
            self.slider.blockSignals(True)
            self.slider.setValue(v)
            self.slider.blockSignals(False)

    def _device_menu(self):
        m = QMenu(self)
        head = QAction("Output device", m)
        head.setEnabled(False)
        m.addAction(head)
        current = self.e.audio.device().id()
        for d in QMediaDevices.audioOutputs():
            a = QAction(d.description(), m)
            a.setCheckable(True)
            a.setChecked(d.id() == current)
            a.triggered.connect(lambda _=False, d=d: self.e.set_device(d))
            m.addAction(a)
        m.exec(self.dev.mapToGlobal(QPoint(0, 0)) - QPoint(0, m.sizeHint().height() + 6))
        m.deleteLater()


# ---- Logo, lyrics ----------------------------------------------------------------------------
class Wordmark(QWidget):
    """Mzeka logo and the compact clover
    (logo_icon.png) when compact. Falls back to plain text if the files are missing."""
    FILES = {"full": "logo.png", "icon": "logo_icon.png"}

    def __init__(self, kind="full", height=30):
        super().__init__()
        self.kind, self.h, self.compact = kind, height, False
        self.pix = {k: QPixmap(str(T.ASSET_DIR / f)) for k, f in self.FILES.items()}
        self.font_ = QFont()
        self.font_.setFamilies(T.FONT_FAMILIES)
        self.font_.setWeight(QFont.Weight.Bold)
        self._fit()

    def set_compact(self, on):
        self.compact = on
        self._fit()

    def set_size(self, height):
        self.h = height
        self._fit()

    def _pix(self):
        pm = self.pix["icon"] if self.compact else self.pix[self.kind]
        return None if pm.isNull() else pm

    def _fit(self):
        pm = self._pix()
        if pm:
            h = int(self.h * 1.15) if self.compact else self.h
            self.setFixedSize(int(h * pm.width() / pm.height()), h)
        else:
            self.font_.setPixelSize(int(self.h * 0.9))
            self.setFixedSize(QFontMetrics(self.font_).horizontalAdvance("Mzeka") + 8, int(self.h * 1.1))
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        pm = self._pix()
        if pm:
            p.drawPixmap(self.rect(), pm)
        else:
            p.setFont(self.font_)
            p.setPen(QColor(T.TEXT))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignVCenter, "Mzeka")


class LyricLine(QLabel):
    clicked = Signal(int)

    def __init__(self, text, ms):
        super().__init__(text)
        self.ms = ms
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setObjectName("lyricLine")
        self.setWordWrap(True)
        self.setProperty("state", "future")
        if ms >= 0:
            self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_state(self, state):
        if self.property("state") != state:
            self.setProperty("state", state)
            self.style().unpolish(self)
            self.style().polish(self)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.ms >= 0:
            self.clicked.emit(self.ms)


class LyricsView(QStackedWidget):
    """Synced lyrics: the current line lights up and scrolls to the middle; click a line to jump."""
    seek_requested = Signal(int)

    def __init__(self, spaced_plain=False):
        super().__init__()
        self.spaced_plain = spaced_plain
        self.msg = EmptyState("", "")
        self.content = QWidget()
        col = QVBoxLayout(self.content)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(12)
        self.notice = QFrame()
        self.notice.setObjectName("lyricNotice")
        hint = QHBoxLayout(self.notice)
        hint.setContentsMargins(0, 0, 6, 0)
        hint.setSpacing(8)
        info = QLabel()
        info.setPixmap(T.icon("info", T.MUTED_BRIGHT, 16).pixmap(16, 16))
        hint.addWidget(info, 0, Qt.AlignmentFlag.AlignTop)
        hint.addWidget(label("These lyrics aren’t synced to the music.", "lyricNoticeText", wrap=True), 1)
        self.notice.hide()
        col.addWidget(self.notice)
        self.scroll = QScrollArea()
        col.addWidget(self.scroll, 1)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget()
        self.lay = QVBoxLayout(body)
        self.lay.setContentsMargins(0, 0, 18, 0)
        self.lay.setSpacing(14)
        self.scroll.setWidget(body)
        self.addWidget(self.msg)
        self.addWidget(self.content)
        self.times, self.lines, self.cur, self._anim = [], [], -1, None

    def show_message(self, title, text=""):
        self.msg.set(title, text)
        self.setCurrentWidget(self.msg)

    def _clear(self):
        self.notice.hide()
        if self._anim:
            self._anim.stop()
            self._anim.deleteLater()
            self._anim = None
        while self.lay.count():
            w = self.lay.takeAt(0).widget()
            if w:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self.times, self.lines, self.cur = [], [], -1

    def set_lyrics(self, data):
        self._clear()
        synced, plain = data.get("synced"), data.get("plain")
        if not synced and not plain:
            self.show_message("No lyrics found", "Nothing was found for this song on LRCLIB.")
            return
        self.notice.setVisible(not synced)
        pad = max(40, self.height() // 2 - 40)
        self.lay.addSpacing(pad if synced else 4)
        if synced:
            for ms, text in synced:
                line = LyricLine(text or "♪", ms)
                line.clicked.connect(self.seek_requested)
                self.lay.addWidget(line)
                self.times.append(ms)
                self.lines.append(line)
        else:
            for text in (plain.splitlines() if self.spaced_plain else [plain]):
                if not text.strip():
                    self.lay.addSpacing(12)
                    continue
                lb = QLabel()
                lb.setTextFormat(Qt.TextFormat.PlainText)
                lb.setText(text)
                lb.setObjectName("lyricPlain")
                lb.setWordWrap(True)
                self.lay.addWidget(lb)
        self.lay.addSpacing(pad if synced else 16)
        self.lay.addStretch(1)
        self.scroll.verticalScrollBar().setValue(0)
        self.setCurrentWidget(self.content)

    def on_position(self, pos, dur):
        if not self.times:
            return
        i = bisect.bisect_right(self.times, pos + 150) - 1
        if i == self.cur:
            return
        previous, self.cur = self.cur, i
        for j in range(max(0, min(i, previous)), max(i, previous) + 1):
            self.lines[j].set_state("current" if j == i else "past" if j < i else "future")
        if i >= 0 and self.isVisible():
            self._scroll_to(i)

    def _scroll_to(self, i):
        line, bar = self.lines[i], self.scroll.verticalScrollBar()
        target = line.y() + line.height() // 2 - self.scroll.viewport().height() // 2
        if self._anim:
            self._anim.stop()
            self._anim.deleteLater()
        self._anim = QPropertyAnimation(bar, b"value", self)
        self._anim.setDuration(350)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.setStartValue(bar.value())
        self._anim.setEndValue(max(0, min(target, bar.maximum())))
        self._anim.start()


# ---- Home dashboard + search suggestions ---------------------------------------------------------
class MediaCard(Clickable):
    """Square cover with title / subtitle underneath (Home: recent songs and playlists)."""
    menu = Signal(object)

    def __init__(self, pixmap, title, subtitle, size=130):
        super().__init__()
        self.setObjectName("card")
        self.setFixedWidth(size + 16)
        v = QVBoxLayout(self)
        v.setContentsMargins(8, 8, 8, 10)
        v.setSpacing(8)
        art = QLabel()
        art.setFixedSize(size, size)
        art.setPixmap(pixmap)
        v.addWidget(art)
        self.title = ElideLabel(title, "trackTitle")
        v.addWidget(self.title)
        v.addWidget(ElideLabel(subtitle, "trackMeta"))

    def contextMenuEvent(self, e):
        self.menu.emit(e.globalPos())


class HScroll(QScrollArea):
    """Horizontal strip of cards. Shift + wheel (or a trackpad swipe) scrolls sideways."""

    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget()
        self.lay = QHBoxLayout(body)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(10)
        self.lay.addStretch(1)
        self.setWidget(body)

    def clear(self):
        while self.lay.count() > 1:
            w = self.lay.takeAt(0).widget()
            if w:
                w.hide()
                w.setParent(None)
                w.deleteLater()

    def add(self, widget):
        self.lay.insertWidget(self.lay.count() - 1, widget)

    def wheelEvent(self, e):
        d = e.angleDelta()
        if abs(d.x()) > abs(d.y()) or e.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            bar = self.horizontalScrollBar()
            bar.setValue(bar.value() - (d.x() or d.y()))
            e.accept()
        else:
            e.ignore()                       # let the page scroll up / down


class SuggestPopup(QFrame):
    """Autocomplete list that appears under the search box while typing."""
    picked = Signal(str)

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("suggest")
        self.rows, self.sel = [], -1
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(6, 6, 6, 6)
        self.v.setSpacing(2)
        self.hide()

    def show_items(self, items, pos, width):
        for b in self.rows:
            b.hide()
            b.setParent(None)
            b.deleteLater()
        self.rows, self.sel = [], -1
        if not items:
            self.hide()
            return
        for text in items:
            b = QPushButton("  " + text)
            b.setObjectName("sugg")
            b.setFixedHeight(36)
            b.setIcon(T.icon("search", T.MUTED, 14))
            b.setIconSize(QSize(14, 14))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, t=text: self.picked.emit(t))
            self.v.addWidget(b)
            self.rows.append(b)
        self.setFixedSize(width, 12 + 38 * len(items))
        self.move(pos)
        self.raise_()
        self.show()

    def move_selection(self, delta):
        if not self.rows:
            return
        self.sel = (self.sel + delta) % len(self.rows)
        for i, b in enumerate(self.rows):
            b.setProperty("sel", i == self.sel)
            b.style().unpolish(b)
            b.style().polish(b)

    def selected_text(self):
        return self.rows[self.sel].text().strip() if 0 <= self.sel < len(self.rows) else None

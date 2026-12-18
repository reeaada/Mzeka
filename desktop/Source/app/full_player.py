"""Mzeka's expanded view. The main window owns playback and the playlist data."""
from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import (QColor, QLinearGradient, QPainter, QPainterPath,
                           QPen, QPixmap, QRadialGradient)
from PySide6.QtWidgets import (QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel,
                               QMenu, QStackedWidget, QVBoxLayout, QWidget)

from . import theme as T
from .core import cover_path, usable_lyrics
from .studio import QueueList, button
from .widgets import ControlRow, ElideLabel, LyricsView, SeekRow, VolumeBox, Wordmark, label, rounded_rect


def artwork_tone(image):
    """Prefer colorful midtones over black bars and lettering."""
    small = image.toImage().scaled(16, 16, Qt.AspectRatioMode.IgnoreAspectRatio,
                                   Qt.TransformationMode.SmoothTransformation)
    total = red = green = blue = 0.
    for y in range(small.height()):
        for x in range(small.width()):
            c = small.pixelColor(x, y)
            v = c.valueF()
            weight = c.alphaF() * (.12 + c.saturationF()) * (.25 + 3 * v * (1-v))
            red += c.red() * weight
            green += c.green() * weight
            blue += c.blue() * weight
            total += weight
    if not total:
        return QColor(72, 28, 32)
    rgb = [v / total for v in (red, green, blue)]
    peak = max(30, max(rgb))
    return QColor(*(round(18 + channel * 75 / peak) for channel in rgb))


class ArtSurface(QWidget):
    """Center-crop wide video thumbnails and portrait artwork to a square."""
    def __init__(self, parent):
        super().__init__(parent)
        self.image = QPixmap()
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setOffset(0, 12)
        shadow.setBlurRadius(46)
        shadow.setColor(QColor(0, 0, 0, 135))
        self.setGraphicsEffect(shadow)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        rect = QRectF(self.rect())
        radius = min(18, min(rect.width(), rect.height()) * .045)
        clip = QPainterPath()
        clip.addRoundedRect(rect, radius, radius)
        p.setClipPath(clip)
        p.fillRect(rect, QColor("#151515"))
        if not self.image.isNull():
            w,h=self.image.width(),self.image.height()
            side=min(w,h)
            p.drawPixmap(rect,self.image,QRectF((w-side)/2,(h-side)/2,side,side))
        p.setPen(QPen(QColor(255, 255, 255, 25), 1))
        p.drawRoundedRect(rect.adjusted(.5, .5, -.5, -.5), radius, radius)


def separator():
    line = QFrame()
    line.setFixedSize(1, 18)
    line.setStyleSheet("background: rgba(255,255,255,0.20); border: none;")
    return line


class NowPlayingView(QWidget):
    def __init__(self, win, parent):
        super().__init__(parent)
        self.win, self.path = win, None
        self.tone = QColor("#421b23")
        self._art_key = self.panel_mode = None
        self._lyric_data = None
        self._resume_lyrics = False
        self.cover = ArtSurface(self)
        self.header = QWidget(self)
        top = QHBoxLayout(self.header)
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(9)
        top.addWidget(Wordmark("full", 21))
        top.addSpacing(7)
        top.addWidget(separator())
        top.addSpacing(5)
        top.addWidget(label("Now playing", "fullLabel"))
        top.addStretch(1)
        self.add = button("save-song", "Add to playlist", self.add_to_playlist, 34, 20)
        self.mini = button("miniplayer", "Mini player (Ctrl+M)", win.open_mini, 34, 19)
        self.back = button("collapse", "Close full player (Esc)", win.close_now_playing, 34, 19)
        top.addWidget(self.add)
        top.addWidget(self.mini)
        top.addSpacing(2)
        top.addWidget(separator())
        top.addSpacing(2)
        top.addWidget(self.back)
        self.build_panel()
        self.build_bar()
        self.set_lyrics_available({})
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def build_panel(self):
        self.panel = QFrame(self)
        self.panel.setObjectName("fullPanel")
        col = QVBoxLayout(self.panel)
        col.setContentsMargins(20, 14, 15, 10)
        col.setSpacing(10)
        heading = QHBoxLayout()
        self.panel_title = label("Queue", "fullPanelTitle")
        self.count = label("", "muted")
        heading.addWidget(self.panel_title)
        heading.addStretch(1)
        heading.addWidget(self.count)
        self.dismiss = button("x", "Close panel", self.close_panel, 30, 16)
        heading.addWidget(self.dismiss)
        col.addLayout(heading)
        self.pages = QStackedWidget()
        self.queue = QueueList(self.win, expanded=True)
        self.lyrics = LyricsView()
        self.pages.addWidget(self.queue)
        self.pages.addWidget(self.lyrics)
        self.equalizer=None
        col.addWidget(self.pages, 1)
        self.panel.hide()
        self.win.engine.position.connect(self.lyrics.on_position)
        self.lyrics.seek_requested.connect(self.win.engine.seek)

    def build_bar(self):
        e = self.win.engine
        self.footer = QFrame(self)
        self.footer.setObjectName("fullBar")
        self.bar_layout = bar = QHBoxLayout(self.footer)
        bar.setSpacing(10)
        self.info = QWidget()
        info = QHBoxLayout(self.info)
        info.setContentsMargins(0, 0, 0, 0)
        info.setSpacing(12)
        self.thumb = QLabel()
        self.thumb.setFixedSize(54, 54)
        info.addWidget(self.thumb)
        titles = QVBoxLayout()
        titles.setContentsMargins(0, 0, 0, 0)
        titles.setSpacing(4)
        titles.addStretch()
        self.title = ElideLabel("", "fullTitle")
        self.artist = ElideLabel("", "fullArtist")
        titles.addWidget(self.title)
        titles.addWidget(self.artist)
        titles.addStretch()
        info.addLayout(titles, 1)
        from .features import Heart
        info.addWidget(Heart(self.win.library,engine=self.win.engine))
        bar.addWidget(self.info, 3)
        center = QVBoxLayout()
        center.setSpacing(2)
        center.addStretch(1)
        self.controls = ControlRow(e, side=True)
        center.addWidget(self.controls, 0, Qt.AlignmentFlag.AlignHCenter)
        self.seek = SeekRow(e)
        center.addWidget(self.seek)
        center.addStretch(1)
        bar.addLayout(center, 5)
        tools = QHBoxLayout()
        tools.setContentsMargins(0, 0, 0, 0)
        tools.setSpacing(5)
        tools.addStretch(1)
        self.tab_lyrics = button("lyrics", "Lyrics", lambda: self.toggle_panel("lyrics"), 34, 20)
        self.tab_queue = button("queue", "Queue", lambda: self.toggle_panel("queue"), 34, 20)
        self.tab_eq = button("equalizer","Equalizer",lambda:self.toggle_panel("eq"),34,20)
        for b in (self.tab_eq, self.tab_lyrics, self.tab_queue):
            b.setCheckable(True)
            b.setObjectName("fullTab")
            tools.addWidget(b)
        self.tool_divider = separator()
        tools.addWidget(self.tool_divider)
        self.vol = VolumeBox(e, 100)
        tools.addWidget(self.vol)
        bar.addLayout(tools, 3)

    def add_to_playlist(self):
        if self.path is None:
            return
        m = QMenu(self)
        self.win.fill_playlist_menu(m, self.path)
        m.exec(self.add.mapToGlobal(self.add.rect().bottomLeft()))
        m.deleteLater()

    def lyrics_active(self):
        return self.panel_mode == "lyrics"

    def reset_lyrics(self):
        keep_open = self.lyrics_active() or self._resume_lyrics
        if self.lyrics_active():
            self.close_panel()
        self._resume_lyrics = keep_open
        self._lyric_data = None
        self.lyrics._clear()
        self.style_lyrics("Checking for lyrics…")

    def style_lyrics(self, tip):
        enabled = self._lyric_data is not None
        self.tab_lyrics.setEnabled(enabled)
        self.tab_lyrics.setChecked(self.lyrics_active() and enabled)
        color = T.ACCENT_TEXT if self.lyrics_active() else T.MUTED_BRIGHT
        self.tab_lyrics.setIcon(T.icon("lyrics", color if enabled else "#6e6e6e", 20))
        self.tab_lyrics.setToolTip(tip)
        self.tab_lyrics.setAccessibleDescription(tip)
        self.tab_lyrics.setCursor(Qt.CursorShape.PointingHandCursor if enabled else Qt.CursorShape.ArrowCursor)

    def set_lyrics_available(self, data):
        self._lyric_data = data if usable_lyrics(data) else None
        available = self._lyric_data is not None
        resume, self._resume_lyrics = self._resume_lyrics, False
        if not available and self.lyrics_active():
            self.close_panel()
        self.style_lyrics("Lyrics" if available else "Lyrics unavailable")
        if resume and available and self.panel_mode is None:
            self.toggle_panel("lyrics")

    def toggle_panel(self, mode):
        if mode == "lyrics" and self._lyric_data is None and not self.lyrics_active():
            return
        self._resume_lyrics = False
        self.panel_mode = None if self.panel_mode == mode else mode
        eq=self.panel_mode=='eq'
        self.tab_eq.setChecked(eq)
        self.tab_eq.setIcon(T.icon("equalizer",T.ACCENT_TEXT if eq else T.MUTED_BRIGHT,20))
        queue = self.panel_mode == "queue"
        self.tab_queue.setChecked(queue)
        self.tab_queue.setIcon(T.icon("queue", T.ACCENT_TEXT if queue else T.MUTED_BRIGHT, 20))
        self.style_lyrics(self.tab_lyrics.toolTip())
        self.panel.setVisible(self.panel_mode is not None)
        self.arrange()
        if eq:
            if self.equalizer is None:
                from .features import SoundControls
                from PySide6.QtWidgets import QScrollArea
                self.equalizer=SoundControls(self.win)
                self.eq_scroll=QScrollArea()
                self.eq_scroll.setFrameShape(QFrame.Shape.NoFrame)
                self.eq_scroll.setWidgetResizable(True)
                self.eq_scroll.setWidget(self.equalizer)
                self.pages.addWidget(self.eq_scroll)
            self.equalizer.sync()
            self.panel_title.setText('Equalizer')
            self.count.hide()
            self.pages.setCurrentWidget(self.eq_scroll)
        elif self.panel_mode == "queue":
            self.panel_title.setText("Queue")
            self.count.show()
            self.pages.setCurrentWidget(self.queue)
            self.refresh_queue()
        elif self.lyrics_active():
            self.panel_title.setText("Lyrics")
            self.count.hide()
            self.pages.setCurrentWidget(self.lyrics)
            self.lyrics.set_lyrics(self._lyric_data)
            QTimer.singleShot(0, self.win.sync_lyrics)

    def close_panel(self):
        if self.panel_mode:
            self.toggle_panel(self.panel_mode)

    def refresh_queue(self):
        if self.panel_mode != "queue":
            return
        e = self.win.engine
        self.count.setText(f"{e.index+1} / {len(e.queue)}")
        self.queue.follow()
        self.sync_queue_art()

    def sync_queue_art(self):
        row = self.queue.live.get(self.win.engine.index)
        if (self.panel_mode == "queue" and row is not None
                and row.track is self.path and not self.cover.image.isNull()):
            row.art.setPixmap(rounded_rect(self.cover.image, 35, 35, 6))

    def update_track(self, path):
        if path is None:
            return
        self.path = path
        title, artist = self.win.library.names(path)
        self.title.set_full_text(title)
        self.artist.set_full_text(artist or path.suffix[1:].upper())
        self.cover.setAccessibleName(title)
        if self.isVisible():
            self.load_art()

    def load_art(self):
        if self.path is None:
            return
        cp = cover_path(self.path)
        try:
            stamp = cp.stat().st_mtime_ns
        except OSError:
            stamp = 0
        data = getattr(self.path, "thumb", None)
        key = (str(self.path), stamp, id(data))
        if self._art_key == key:
            return
        self._art_key = key
        pix = QPixmap(str(cp)) if stamp else QPixmap()
        if pix.isNull() and data:
            pix.loadFromData(data)
        if pix.isNull():
            vinyl = QPixmap(str(T.ASSET_DIR / "vinyl.jpg"))
            # Align the record spindle in the existing panoramic Home graphic.
            side = round(vinyl.height() * .95)
            cx, cy = round(vinyl.width() * .802), round(vinyl.height() * .522)
            pix = vinyl.copy(cx - side//2, cy - side//2, side, side)
        self.cover.image = pix
        self.thumb.setPixmap(rounded_rect(pix, 54, 54, 8))
        self.sync_queue_art()
        self.tone = artwork_tone(pix)
        self.cover.update()
        self.arrange()
        self.update()

    def showEvent(self, event):
        super().showEvent(event)
        self.load_art()
        self.arrange()
        self.setFocus()

    def hideEvent(self, event):
        super().hideEvent(event)
        self._resume_lyrics = False
        self.close_panel()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange()

    def arrange(self):
        w, h = self.width(), self.height()
        compact = w < 760
        pad = 16 if compact else 28
        footer_h = 84 if compact else 90
        top = 62 if compact else 74
        self.header.setGeometry(pad, 9 if compact else 15, w-2*pad, 42)
        self.footer.setGeometry(0, h-footer_h, w, footer_h)
        self.bar_layout.setContentsMargins(pad, 8, pad, 8)
        self.thumb.setVisible(not compact)
        self.vol.slider.setVisible(not compact)
        # Leave the middle column its full share of the bar on narrow windows.
        self.vol.slider.setFixedWidth(100 if w >= 1040 else 68 if w >= 800 else 60)
        self.tool_divider.setVisible(not compact)
        self.controls.layout().setSpacing(3 if compact else 9)
        self.seek.layout().setSpacing(4 if compact else 10)
        bottom = h-footer_h-20
        stage_width = w
        side_by_side = w >= 850 or self.lyrics_active()
        if self.panel_mode:
            pw = min(500, int(w*.365)) if side_by_side else min(570, w-2*pad)
            if self.panel_mode=='eq' and side_by_side:
                pw=min(575,max(430,int(w*.405)))
            if self.lyrics_active() and w < 850:
                pw = int(w*.49)
            if self.lyrics_active():
                compact_lyrics = pw < 365
                if self.lyrics.property("smallPanel") != compact_lyrics:
                    self.lyrics.setProperty("smallPanel", compact_lyrics)
                    self.lyrics.setStyleSheet("#lyricLine, #lyricPlain { font-size: 18px; }" if compact_lyrics else "")
            px = w-pad-pw if side_by_side else (w-pw)//2
            self.panel.setGeometry(px, top, pw, bottom-top)
            if side_by_side:
                stage_width = px
        self.cover.setVisible(not self.panel_mode or side_by_side)
        side = min(650, int((h-footer_h)*.73), bottom-top-10, stage_width-2*pad-16)
        cw=ch=max(1,side)
        cy = (top+bottom)//2 if self.panel_mode else (h-footer_h)//2+12
        self.cover.setGeometry((stage_width-cw)//2, cy-ch//2, cw, ch)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), Qt.GlobalColor.black)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        stage = QRectF(9, 9, self.width()-18, self.height()-self.footer.height()-17)
        mask = QPainterPath()
        mask.addRoundedRect(stage, 14, 14)
        p.setClipPath(mask)
        shade = QLinearGradient(0, 0, 0, stage.height())
        shade.setColorAt(0, self.tone.darker(119))
        shade.setColorAt(.65, self.tone.darker(182))
        shade.setColorAt(1, QColor("#0e0e0f"))
        p.fillRect(stage, shade)
        glow = QRadialGradient(self.cover.geometry().center(), max(1, stage.width()*.56))
        light = self.tone.lighter(140)
        light.setAlpha(116)
        glow.setColorAt(0, light)
        glow.setColorAt(1, Qt.GlobalColor.transparent)
        p.fillRect(stage, glow)

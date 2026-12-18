"""The library dashboard and persistent playback controls."""
from PySide6.QtCore import QPoint, QRectF, QSaveFile, QIODevice, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QImage, QImageReader, QImageWriter, QPainter, QPixmap, QShortcut
from PySide6.QtWidgets import (QButtonGroup, QFileDialog, QFrame, QHBoxLayout, QLabel, QMenu,
                               QScrollArea, QSizePolicy, QStackedWidget, QToolButton, QVBoxLayout,
                               QWidget)

from . import theme as T
from .cover_editor import CoverEditor, Framing, backdrop, paint_cover
from .core import APP_VERSION, DATA_DIR, LIBRARY_DIR, FALLBACK_DIR, fmt_secs
from .widgets import (Clickable, ControlRow, DownloadBadge, ElideLabel, HScroll, LyricsView, MediaCard,
                     SeekRow, RowList, WindowedRows, VolumeBox, Wordmark, act, cover, label, pill,
                     playlist_cover)

TAB_HOME, TAB_PLAYLISTS, TAB_MEDIA, TAB_SEARCH, TAB_CREDIT = range(5)


def button(icon, tip, slot, size=30, glyph=16):
    b = QToolButton()
    b.setObjectName("ctlSm")
    b.setFixedSize(size, size)
    b.setIconSize(QSize(glyph, glyph))
    b.setIcon(T.icon(icon, T.TEXT, glyph))
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.setToolTip(tip)
    b.setAccessibleName(tip)
    b.clicked.connect(lambda: slot())
    return b


def section(text):
    return label(text, "section")


def clear_layout(layout):
    while layout.count():
        w = layout.takeAt(0).widget()
        if w:
            w.hide()
            w.deleteLater()


class Sidebar(QFrame):
    selected = Signal(int)
    ITEMS = [("home", "Home"), ("list", "Playlists"), ("music", "All Medias"),
             ("search", "Search / Browse")]

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.compact = False
        self.page = TAB_HOME
        self.setObjectName("sidebar")
        self.v = v = QVBoxLayout(self)
        v.setSpacing(6)
        self.mark = Wordmark("full", 25)
        v.addWidget(self.mark, 0, Qt.AlignmentFlag.AlignHCenter)
        v.addSpacing(24)
        self.group = QButtonGroup(self)
        self.buttons = []
        for i, (icon, title) in enumerate(self.ITEMS):
            b = pill("", "nav", lambda i=i: self.select(i), 42)
            b.setCheckable(True)
            b.setIconSize(QSize(17, 17))
            b.setIcon(T.icon(icon, T.TEXT, 17))
            b.setAccessibleName(title)
            b.setToolTip(title)
            self.group.addButton(b)
            self.buttons.append(b)
            v.addWidget(b)
        v.addSpacing(12)
        self.sep = QFrame()
        self.sep.setObjectName("sep")
        self.sep.setFixedHeight(1)
        v.addWidget(self.sep)
        self.shortcuts = QWidget()
        col = QVBoxLayout(self.shortcuts)
        col.setContentsMargins(4, 6, 0, 0)
        col.setSpacing(7)
        h = QHBoxLayout()
        h.addWidget(label("PLAYLISTS", "eyebrow", spacing=1.5))
        h.addStretch(1)
        h.addWidget(button("plus", "New playlist", self.create, 26))
        col.addLayout(h)
        self.links = RowList()
        col.addWidget(self.links, 1)
        v.addWidget(self.shortcuts, 1)
        self.gap = QWidget()
        v.addWidget(self.gap, 1)
        self.folder = pill("", "nav", self.open_folder, 38)
        self.folder.setIcon(T.icon("folder", T.MUTED_BRIGHT, 16))
        self.folder.setToolTip("Open music folder")
        v.addWidget(self.folder)
        win.playlists.changed.connect(self.refresh)
        self.refresh()

    def create(self):
        self.select(TAB_PLAYLISTS)
        self.win.new_playlist()

    def open_folder(self):
        def show(path):
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

        parents = {path.parent for path in self.win.library.tracks}
        if FALLBACK_DIR in parents and LIBRARY_DIR in parents:
            menu = QMenu(self)
            act(menu, "Music / Sonora", lambda: show(LIBRARY_DIR))
            act(menu, "Mzeka downloads", lambda: show(FALLBACK_DIR))
            menu.exec(self.folder.mapToGlobal(QPoint(0, self.folder.height())))
            menu.deleteLater()
        else:
            show(FALLBACK_DIR if FALLBACK_DIR in parents or not LIBRARY_DIR.is_dir() else LIBRARY_DIR)

    def refresh(self):
        self.links.clear()
        pls = self.win.playlists
        for name in pls.data:
            row = Clickable()
            row.setObjectName("song")
            row.setFixedHeight(46)
            h = QHBoxLayout(row)
            h.setContentsMargins(2, 0, 4, 0)
            h.setSpacing(10)
            pic = QLabel()
            pic.setPixmap(playlist_cover(pls, name, pls.tracks(name, limit=4), 32, 6))
            h.addWidget(pic)
            h.addWidget(ElideLabel(name, "songTitle"), 1)
            row.clicked.connect(lambda n=name: self.win.open_playlist(n))
            self.links.add(row)
        self.show_shortcuts()

    def show_shortcuts(self):
        show = not self.compact and self.page not in (TAB_PLAYLISTS, TAB_SEARCH) and bool(self.win.playlists.data)
        self.shortcuts.setVisible(show)
        self.gap.setVisible(not show)
        self.sep.setVisible(show)

    def set_compact(self, on):
        self.setFixedWidth(62 if on else 202)
        side = 8 if on else 12
        self.v.setContentsMargins(side, 20, side, 12)
        self.mark.set_compact(on)
        self.compact = on
        self.show_shortcuts()
        for b, title in zip(self.buttons + [self.folder], [x[1] for x in self.ITEMS] + ["Music folder"]):
            b.setText("" if on else "  " + title)
            b.setStyleSheet("QPushButton#nav { padding: 0; text-align: center; }" if on else "")

    def select(self, i):
        self.set_page(i)
        self.selected.emit(i)

    def set_page(self, i):
        self.page = i
        self.show_shortcuts()
        if i == TAB_CREDIT:
            self.group.setExclusive(False)
            for b in self.buttons:
                b.setChecked(False)
            self.group.setExclusive(True)
        else:
            self.buttons[i].setChecked(True)


class Tools(QFrame):
    def __init__(self, win):
        super().__init__()
        self.setObjectName("tools")
        self.setFixedHeight(46)
        h = QHBoxLayout(self)
        h.setContentsMargins(9, 0, 9, 0)
        h.setSpacing(6)
        from .features import sound
        h.addWidget(button('equalizer','Audio settings',lambda:sound(win),30,18))
        h.addWidget(button("miniplayer", "Mini player (Ctrl+M)", win.open_mini, 30, 17))
        sep = QFrame()
        sep.setFixedSize(1, 16)
        sep.setObjectName("sep")
        h.addWidget(sep)
        self.version = pill(APP_VERSION, "profile", lambda: win.sidebar.select(TAB_CREDIT), 29)
        self.version.setToolTip("About Mzeka")
        h.addWidget(self.version)


class SongLine(Clickable):
    """A single-click row, either in the central table or the queue."""
    def __init__(self, win, t, i, action, small=False):
        super().__init__()
        title, artist = win.library.names(t)
        self.track=t
        self.queue_index=i if small else None
        self.engine=win.engine
        self.origin=None
        if small:
            self.setToolTip('Drag to reorder · Click to play')
        self.setObjectName("song")
        self.setFixedHeight(49 if small else 50)
        self.clicked.connect(action)
        h = QHBoxLayout(self)
        h.setSpacing(9)
        h.setContentsMargins(2 if small else 6, 0, 3, 0)
        if not small:
            idx = label(str(i+1), "muted", Qt.AlignmentFlag.AlignCenter)
            idx.setFixedWidth(21)
            h.addWidget(idx)
        side = 35 if small else 36
        self.art = art = QLabel()
        art.setFixedSize(side, side)
        art.setPixmap(cover(t, side, 6))
        h.addWidget(art)
        self.title = ElideLabel(title, "songTitle")
        sub = ElideLabel(artist or "Unknown artist", "fine" if small else "muted")
        secs = win.library.duration(t)
        self.badge = DownloadBadge(win.library, t, 15 if small else 17)
        if small:
            col = QVBoxLayout()
            col.setSpacing(2)
            col.addStretch(1)
            col.addWidget(self.title)
            col.addWidget(sub)
            col.addStretch(1)
            h.addLayout(col, 1)
            h.addWidget(self.badge)
            if secs:
                h.addWidget(label(fmt_secs(secs), "fine"))
            else:
                h.addWidget(button("play", "Play " + title, action, 24, 11))
            opts=button('more','Queue options',lambda:self.options(win,action,opts),24,15)
            h.addWidget(opts)
        else:
            h.addWidget(self.title, 5)
            h.addWidget(sub, 4)
            h.addWidget(self.badge)
            self.source = label(fmt_secs(secs) if secs else "—", "muted", Qt.AlignmentFlag.AlignCenter)
            self.source.setFixedWidth(62)
            h.addWidget(self.source)
            h.addWidget(button("play", "Play " + title, action, 28, 13))
            opts = button("more", "More", lambda: self.options(win, action, opts), 28)
            h.addWidget(opts)

    def mousePressEvent(self,event):
        if self.queue_index is not None and event.button()==Qt.MouseButton.LeftButton:
            self.origin=event.globalPosition().y()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self,event):
        if self.origin is not None and abs(event.globalPosition().y()-self.origin)>6:
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            self.setStyleSheet('QFrame#song {background:#353535;border-radius:6px;}')

    def mouseReleaseEvent(self,event):
        if self.origin is not None:
            delta=event.globalPosition().y()-self.origin
            self.origin=None
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            self.setStyleSheet('')
            if abs(delta)>6:
                last=len(self.engine.queue)-1
                dest=max(0,min(last,self.queue_index+round(delta/self.height())))
                self.engine.move(self.queue_index,dest)
                return
        super().mouseReleaseEvent(event)

    def options(self, win, action, anchor):
        menu = QMenu(self)
        act(menu, "Play", action)
        win.playlist_menu(menu, self.track)
        if self.queue_index is not None:
            menu.addSeparator()
            act(menu,'Remove from queue',lambda:win.engine.remove(self.queue_index))
            act(menu,'Clear queue',win.engine.clear)
        menu.exec(anchor.mapToGlobal(QPoint(0, anchor.height())))
        menu.deleteLater()

    def mark(self, current):
        self.title.setStyleSheet("color: " + (T.ACCENT_TEXT if self.track == current else T.TEXT))


class HistoryBanner(QFrame):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.background_path = DATA_DIR / "home-background.png"
        self.default_art = QPixmap(str(T.ASSET_DIR / "vinyl.jpg"))
        self.art = QPixmap()
        self.framing = Framing(.72, vinyl=True)
        if self.background_path.is_file():
            saved = self.read_background(self.background_path)
            if not saved.isNull():
                self.framing = Framing.decode(saved.text("MzekaCover"))
                self.art = QPixmap.fromImage(saved)
        self.custom_art = not self.art.isNull()
        if not self.custom_art:
            self.art = self.default_art
        self.soft = backdrop(self.art)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.history = QWidget()
        outer.addWidget(self.history)
        self.v = v = QVBoxLayout(self.history)
        v.setSpacing(7)
        v.addStretch(1)
        self.title = label("Recently Played")
        v.addWidget(self.title)
        self.meta = label("", "heroMeta")
        v.addWidget(self.meta)
        v.addSpacing(9)
        h = QHBoxLayout()
        h.setSpacing(8)
        self.play = pill("  Play all", "paper", self.play_all, 36)
        self.find = pill("  Search", "paper", win.focus_library, 36)
        self.find.setIcon(T.icon("search", "#101010", 15))
        self.play.setIcon(T.icon("play", "#101010", 13))
        self.library = pill("  All Medias", "frost", lambda: win.sidebar.select(TAB_MEDIA), 36)
        self.library.setIcon(T.icon("music", T.TEXT, 15))
        self.folder = pill("  Music folder", "frost", win.sidebar.open_folder, 36)
        self.folder.setIcon(T.icon("folder", T.TEXT, 15))
        for b in (self.play, self.find, self.library, self.folder):
            h.addWidget(b)
        h.addStretch(1)
        v.addLayout(h)
        v.addStretch(1)
        self.set_density(1)

        # Overlay the control so changing the image never moves the title or playback buttons.
        self.edit = button("image", "Change or adjust cover", self.show_background_menu, 34, 18)
        self.edit.setObjectName("bannerEdit")
        self.edit.setParent(self)
        self.edit.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        shortcut = QShortcut(Qt.Key.Key_Return, self.edit)
        shortcut.setContext(Qt.ShortcutContext.WidgetShortcut)
        shortcut.activated.connect(self.show_background_menu)
        self.background_menu = QMenu(self)
        self.background_menu.setObjectName("bannerMenu")
        self.adjust_action = act(self.background_menu, "Adjust cover…", self.adjust_background)
        self.choose_action = act(self.background_menu, "Choose image…", self.choose_background)
        self.restore_action = act(self.background_menu, "Restore red vinyl", self.restore_background)
        self.restore_action.setEnabled(self.custom_art)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.edit.move(self.width() - self.edit.width() - 12, 12)

    def show_background_menu(self):
        edge = self.edit.mapToGlobal(QPoint(self.edit.width(), self.edit.height() + 6))
        self.background_menu.popup(edge - QPoint(self.background_menu.sizeHint().width(), 0))

    def contextMenuEvent(self, event):
        self.background_menu.popup(event.globalPos())

    @staticmethod
    def read_background(path):
        reader = QImageReader(str(path))
        reader.setAutoTransform(True)
        size = reader.size()
        if not size.isValid() or bytes(reader.format()).lower() not in (b"jpg", b"jpeg", b"png", b"webp", b"bmp"):
            return QImage()
        if max(size.width(), size.height()) > 3200:
            reader.setScaledSize(size.scaled(3200, 3200, Qt.AspectRatioMode.KeepAspectRatio))
        return reader.read()

    def set_background(self, art, custom, framing=None):
        self.art, self.custom_art = art, custom
        self.framing = framing or (Framing() if custom else Framing(.72, vinyl=True))
        self.soft = backdrop(art)
        self.restore_action.setEnabled(custom)
        self.update()

    def adjust_background(self):
        CoverEditor(self, self.art, self.framing, button).open()

    def choose_background(self):
        path, _ = QFileDialog.getOpenFileName(
            self.win, "Choose a Recently Played background", "",
            "Images (*.jpg *.jpeg *.png *.webp *.bmp)")
        if not path:
            return
        art = QPixmap.fromImage(self.read_background(path))
        if art.isNull():
            T.notify(self.win, "Couldn’t open that image", "Choose a JPG, PNG, WebP or BMP image.")
            return
        CoverEditor(self, art, Framing(), button).open()

    def save_background(self, art, framing):
        # Commit the uncropped image and its framing together. Earlier copies have no
        # metadata and open with the original centered crop.
        if framing.vinyl and framing == framing.reset():
            return self.restore_background()
        try:
            self.background_path.parent.mkdir(parents=True, exist_ok=True)
            output = QSaveFile(str(self.background_path))
            if not output.open(QIODevice.OpenModeFlag.WriteOnly):
                raise OSError(output.errorString())
            writer = QImageWriter(output, b"png")
            writer.setText("MzekaCover", framing.encode())
            if not writer.write(art.toImage()):
                output.cancelWriting()
                raise OSError("The image could not be saved.")
            if not output.commit():
                raise OSError(output.errorString())
        except OSError as exc:
            T.notify(self.win, "Couldn’t save the background", str(exc))
            return False
        self.set_background(art, True, framing)
        return True

    def restore_background(self):
        try:
            self.background_path.unlink(missing_ok=True)
        except OSError as exc:
            T.notify(self.win, "Couldn’t restore the background", str(exc))
            return False
        self.set_background(self.default_art, False)
        return True

    def play_all(self):
        if self.tracks:
            self.win.engine.play_queue(self.tracks, 0)

    def update_history(self, tracks):
        self.tracks = tracks
        local = bool(self.win.library.tracks)
        self.play.setVisible(bool(tracks))
        self.find.setVisible(not tracks)
        self.folder.setVisible(not local and not tracks)
        self.library.setVisible(local)
        n = len(tracks)
        self.meta.setText(("1 song" if n == 1 else f"{n} songs") if n else "Songs you play will appear here.")

    def set_density(self, k):
        self.setFixedHeight((150, 194, 231, 264)[k])
        left = (16, 23, 30, 38)[k]
        self.v.setContentsMargins(left, 6, 8, 6)
        self.title.setStyleSheet(f"font-size: {(26, 31, 39, 46)[k]}px; font-weight: 700;")

    def paintEvent(self, event):
        self.draw_artwork(QPainter(self), QRectF(self.rect()))

    def draw_artwork(self, p, rect, lyrics=False):
        frame = self.framing
        if lyrics and not self.custom_art:
            frame = Framing(.87, vinyl=True)
        paint_cover(p, rect, self.art, frame, self.soft, lyrics)


class HomeLyrics(QFrame):
    """A full page using the same artwork as Recently Played, with its own scroll position."""
    def __init__(self, win, banner):
        super().__init__()
        self.banner = banner
        col = QVBoxLayout(self)
        col.setSpacing(12)
        heading = QHBoxLayout()
        heading.setSpacing(10)
        icon = QLabel()
        icon.setPixmap(T.icon("lyrics", T.ACCENT_TEXT, 21).pixmap(21, 21))
        heading.addWidget(icon)
        heading.addWidget(label("Lyrics", "homeLyricsTitle"))
        heading.addStretch(1)
        self.close_lyrics = button("x", "Close lyrics", win.close_home_lyrics, 32, 18)
        heading.addWidget(self.close_lyrics)
        col.addLayout(heading)
        self.lyrics = LyricsView(spaced_plain=True)
        self.lyrics.setObjectName("homeLyrics")
        self.lyrics.lay.setSpacing(12)
        self.lyrics.seek_requested.connect(win.engine.seek)
        win.engine.position.connect(self.lyrics.on_position)
        col.addWidget(self.lyrics, 1)
        self.compact = None

    def resizeEvent(self, event):
        super().resizeEvent(event)
        compact = self.width() < 650 or self.height() < 430
        if self.compact == compact:
            return
        self.compact = compact
        margins = (18, 12, 12, 12) if compact else (32, 20, 20, 20)
        self.layout().setContentsMargins(*margins)
        self.lyrics.lay.setSpacing(9 if compact else 12)
        self.lyrics.setStyleSheet("#lyricLine, #lyricPlain { font-size: 19px; }" if compact else "")

    def paintEvent(self, event):
        self.banner.draw_artwork(QPainter(self), QRectF(self.rect()), lyrics=True)


class HomePage(QStackedWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.dashboard = QScrollArea()
        self.dashboard.setWidgetResizable(True)
        self.dashboard.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget()
        v = QVBoxLayout(body)
        v.setContentsMargins(0, 0, 0, 12)
        v.setSpacing(0)
        self.hero = HistoryBanner(win)
        v.addWidget(self.hero)
        v.addSpacing(16)
        self.local = section("All Medias")
        v.addWidget(self.local)
        self.rows = QVBoxLayout()
        self.rows.setSpacing(0)
        v.addLayout(self.rows)
        self.more = pill("Show all", "link", self.toggle, 28)
        v.addWidget(self.more, 0, Qt.AlignmentFlag.AlignRight)
        v.addSpacing(10)
        heading = QHBoxLayout()
        heading.addWidget(section("Playlists"))
        heading.addStretch(1)
        self.create = button("plus", "Create playlist", win.sidebar.create, 30, 17)
        heading.addWidget(self.create)
        self.view = pill("View all", "link", lambda: win.sidebar.select(TAB_PLAYLISTS), 30)
        heading.addWidget(self.view)
        v.addLayout(heading)
        v.addSpacing(8)
        self.playlists = HScroll()
        self.playlists.setFixedHeight(218)
        v.addWidget(self.playlists)
        self.empty = QFrame()
        self.empty.setObjectName("emptyPlaylists")
        blank = QVBoxLayout(self.empty)
        blank.setContentsMargins(20, 24, 20, 24)
        blank.setSpacing(14)
        icon = QLabel()
        icon.setPixmap(T.icon("list", T.MUTED_BRIGHT, 26).pixmap(26, 26))
        blank.addWidget(icon, 0, Qt.AlignmentFlag.AlignHCenter)
        blank.addWidget(label("No playlists yet", "subtitle", Qt.AlignmentFlag.AlignCenter))
        actions = QHBoxLayout()
        actions.addStretch(1)
        actions.addWidget(pill("New playlist", "primary", win.sidebar.create))
        actions.addWidget(pill("Import from Spotify", "secondary", self.import_list))
        actions.addStretch(1)
        blank.addLayout(actions)
        v.addWidget(self.empty)
        v.addStretch(1)
        self.dashboard.setWidget(body)
        self.lyrics_page = HomeLyrics(win, self.hero)
        self.addWidget(self.dashboard)
        self.addWidget(self.lyrics_page)
        self.expanded = False
        win.library.changed.connect(self.refresh)
        win.recents.changed.connect(self.refresh_tracks)
        win.recents.playlist_changed.connect(self.refresh_playlists)
        win.playlists.changed.connect(self.refresh_playlists)
        self.refresh()

    def show_lyrics(self, data):
        self.setCurrentWidget(self.lyrics_page)
        self.lyrics_page.layout().activate()
        self.lyrics_page.lyrics.set_lyrics(data)
        QTimer.singleShot(0, self.win.sync_lyrics)

    def hide_lyrics(self):
        if self.currentWidget() == self.lyrics_page:
            self.lyrics_page.lyrics._clear()
            self.setCurrentWidget(self.dashboard)

    def import_list(self):
        self.win.sidebar.select(TAB_PLAYLISTS)
        self.win.lists.btn_import.click()

    def toggle(self):
        if not self.win.recents.tracks():
            self.win.sidebar.select(TAB_MEDIA)
            return
        self.expanded = not self.expanded
        self.refresh_tracks()

    def refresh(self):
        self.refresh_tracks()
        self.refresh_playlists()

    def refresh_tracks(self):
        win = self.win
        recent = win.recents.tracks()
        self.hero.update_history(recent)
        tracks = recent or win.library.tracks
        self.local.setVisible(not recent and bool(tracks))
        if not recent:
            self.expanded = False
        self.more.setVisible(len(tracks) > 5)
        self.more.setText("Show less" if self.expanded else "Show all")
        clear_layout(self.rows)
        self.lines = []
        for i, t in enumerate(tracks[:20 if self.expanded else 5]):
            row = SongLine(win, t, i, lambda i=i, queue=tracks: win.engine.play_queue(queue, i))
            self.rows.addWidget(row)
            self.lines.append(row)
        self.mark(win.engine.current)

    def refresh_playlists(self):
        win = self.win
        pls = win.playlists
        names = win.recents.playlists(set(pls.data))
        names += [n for n in pls.data if n not in names]
        self.playlists.clear()
        self.playlists.setVisible(bool(names))
        self.view.setVisible(bool(names))
        self.create.setVisible(bool(names))
        self.empty.setVisible(not names)
        for n in names[:12]:
            tracks = pls.tracks(n)
            title = "1 song" if len(tracks) == 1 else f"{len(tracks)} songs"
            card = MediaCard(playlist_cover(pls, n, tracks, 130, 11), n, title)
            card.clicked.connect(lambda n=n: win.open_playlist(n))
            self.playlists.add(card)

    def mark(self, current):
        for line in self.lines:
            line.mark(current)


class QueueList(WindowedRows):
    """The sidebar and expanded player use the same queue and follow the playing song."""
    def __init__(self, win, expanded=False):
        self.win = win
        self.source = None
        self.index = -1
        super().__init__(56 if expanded else 49, self.make_song,
                         right=6 if expanded else 0, bottom=8 if expanded else 16)
        self.verticalScrollBar().rangeChanged.connect(self.schedule_reveal)

    def make_song(self, i):
        row = SongLine(self.win, self.source[i], i, lambda: self.win.engine.jump(i), small=True)
        row.setFixedHeight(self.row_height)
        if i == self.index:
            row.mark(self.source[i])
        return row

    def follow(self):
        engine = self.win.engine
        if self.index in self.live:
            self.live[self.index].mark(None)
        self.index = engine.index
        if self.source is not engine.queue:
            self.source = engine.queue
            self.reset(len(self.source))
        self.reveal(self.index)
        if self.index in self.live:
            self.live[self.index].mark(engine.current)
        self.schedule_reveal()

    def schedule_reveal(self):
        QTimer.singleShot(0, self.reveal_track)

    def reveal_track(self):
        self.reveal(self.index)


class PlayerPanel(QFrame):
    """Optional Now playing sidebar, shared by the dashboard pages."""
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.track = None
        self.setObjectName("playerPanel")
        self.setFixedWidth(236)
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 11, 14, 8)
        v.setSpacing(7)
        h = QHBoxLayout()
        h.addWidget(label("Now playing", "railHead"))
        h.addStretch(1)
        h.addWidget(button("expand", "Open full player", win.open_now_playing, 28, 15))
        self.dismiss = button("x", "Close queue", win.close_queue, 28, 15)
        h.addWidget(self.dismiss)
        v.addLayout(h)
        self.cover = Clickable()
        self.cover.setToolTip("Open full player")
        self.cover.clicked.connect(win.open_now_playing)
        self.pic = QLabel(self.cover)
        self.pic.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        v.addWidget(self.cover, 0, Qt.AlignmentFlag.AlignHCenter)
        self.title = ElideLabel("", "playerTitle")
        self.artist = ElideLabel("", "muted")
        v.addWidget(self.title)
        v.addWidget(self.artist)
        v.addSpacing(4)
        self.caption = label("Queue", "railHead")
        line=QHBoxLayout()
        line.addWidget(self.caption,1)
        line.addWidget(button('trash','Clear queue',win.engine.clear,26,15))
        v.addLayout(line)
        self.list = QueueList(win)
        v.addWidget(self.list, 1)
        self.set_density(False)

    def set_density(self, short):
        side = 124 if short else 206
        self.cover.setFixedSize(side, side)
        self.pic.setFixedSize(side, side)
        self.paint_cover()

    def showEvent(self, event):
        super().showEvent(event)
        self.paint_cover()

    def paint_cover(self):
        if self.track is not None and not self.isHidden():
            self.pic.setPixmap(cover(self.track, self.pic.width(), 10))

    def set_track(self, track, title, artist):
        self.track = track
        self.title.set_full_text(title)
        self.artist.set_full_text(artist or track.suffix[1:].upper())
        self.paint_cover()
        if not self.isHidden():
            self.refresh_queue()

    def refresh_queue(self):
        e = self.win.engine
        self.caption.setText(f"Queue    {e.index + 1} / {len(e.queue)}")
        self.list.follow()


class BottomPlayer(QFrame):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.sub = ""
        self.setObjectName("bottomPlayer")
        self.setFixedHeight(90)
        h = QHBoxLayout(self)
        h.setContentsMargins(28, 8, 28, 8)
        h.setSpacing(10)
        self.info = Clickable()
        self.info.setToolTip("Open full player")
        self.info.clicked.connect(win.open_now_playing)
        self.art = QLabel()
        self.art.setFixedSize(54, 54)
        self.art.setPixmap(T.app_icon().pixmap(36, 36))
        self.art.setAlignment(Qt.AlignmentFlag.AlignCenter)
        text = QVBoxLayout()
        text.setSpacing(4)
        text.addStretch(1)
        self.title = ElideLabel("Nothing playing", "songTitle")
        self.byline = ElideLabel("", "muted")
        self.byline.hide()
        text.addWidget(self.title)
        text.addWidget(self.byline)
        text.addStretch(1)
        info = QHBoxLayout(self.info)
        info.setContentsMargins(0, 0, 0, 0)
        info.setSpacing(10)
        info.addWidget(self.art)
        info.addLayout(text, 1)
        from .features import Heart
        info.addWidget(Heart(win.library,engine=win.engine))
        h.addWidget(self.info, 3)
        self.transport = QWidget()
        center = QVBoxLayout(self.transport)
        center.setSpacing(2)
        center.setContentsMargins(0, 0, 0, 0)
        center.addStretch(1)
        self.controls = ControlRow(win.engine, side=True, toggle=win.toggle_playback)
        center.addWidget(self.controls, 0, Qt.AlignmentFlag.AlignCenter)
        self.seek = SeekRow(win.engine)
        center.addWidget(self.seek)
        center.addStretch(1)
        h.addWidget(self.transport, 5)
        right = QWidget()
        self.tools = tools = QHBoxLayout(right)
        tools.setContentsMargins(0, 0, 0, 0)
        tools.setSpacing(5)
        tools.addStretch(1)
        self.tab_lyrics = button("lyrics", "Lyrics", win.toggle_home_lyrics, 34, 20)
        self.tab_queue = button("queue", "Now playing and queue", win.toggle_queue, 34, 20)
        for b in (self.tab_lyrics, self.tab_queue):
            b.setObjectName("fullTab")
            b.setCheckable(True)
            tools.addWidget(b)
        self.style_lyrics(False, False, "Play a song to check for lyrics")
        self.style_queue(False)
        self.divider = QFrame()
        self.divider.setObjectName("sep")
        self.divider.setFixedSize(1, 18)
        tools.addWidget(self.divider)
        self.volume = VolumeBox(win.engine, 94)
        tools.addWidget(self.volume)
        self.expand = button("expand", "Open full player", win.open_now_playing, 30, 16)
        tools.addWidget(self.expand)
        h.addWidget(right, 3)
        for child in (self.info, self.expand):
            child.setEnabled(False)
        win.engine.status.connect(self.status)
        win.engine.state_changed.connect(self.state)

    @staticmethod
    def style_tab(tab, icon, enabled, checked, tip):
        tab.setEnabled(enabled)
        tab.setChecked(checked)
        color = T.ACCENT_TEXT if checked else T.MUTED_BRIGHT
        tab.setIcon(T.icon(icon, color if enabled else "#6e6e6e", 20))
        tab.setToolTip(tip)
        tab.setAccessibleDescription(tip)
        tab.setCursor(Qt.CursorShape.PointingHandCursor if enabled else Qt.CursorShape.ArrowCursor)

    def style_lyrics(self, enabled, checked, tip):
        self.style_tab(self.tab_lyrics, "lyrics", enabled, checked, tip)

    def style_queue(self, checked):
        enabled = self.win.engine.current is not None
        tip = "Hide queue" if checked else "Show now playing and queue"
        self.style_tab(self.tab_queue, "queue", enabled, checked, tip)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        # Let the two tabs fit without moving the center transport or shrinking the seek bar.
        w = self.width()
        self.tools.setSpacing(2 if 760 <= w < 860 else 5)
        self.expand.setVisible(w >= 760)
        reserve = 150 if w < 860 else 166
        self.volume.slider.setFixedWidth(min(94, max(36, (w-76)*3//11 - reserve)))

    def set_compact(self, compact):
        pad = 16 if compact else 28
        self.layout().setContentsMargins(pad, 8, pad, 8)
        self.setFixedHeight(84 if compact else 90)
        self.controls.layout().setSpacing(3 if compact else 9)
        self.seek.layout().setSpacing(4 if compact else 10)
        self.volume.slider.setVisible(not compact)
        self.divider.setVisible(not compact)

    def clear_track(self):
        self.info.setEnabled(False)
        self.expand.setEnabled(False)
        self.title.set_full_text("Nothing playing")
        self.byline.hide()
        self.sub = ""
        self.art.setPixmap(T.app_icon().pixmap(36, 36))

    def set_track(self, track, title, artist):
        for child in (self.info, self.transport, self.expand):
            child.setEnabled(True)
        self.sub = artist or track.suffix[1:].upper()
        self.byline.show()
        self.title.set_full_text(title)
        self.byline.set_full_text(self.sub)
        self.art.setPixmap(cover(track, 54, 8))

    def status(self, message):
        self.byline.set_full_text(message)

    def state(self, playing):
        if playing:
            self.status(self.sub)

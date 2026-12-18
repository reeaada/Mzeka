"""Main window, library pages, search and dialogs."""
from collections import OrderedDict
from pathlib import Path
from time import monotonic

from PySide6.QtCore import QFileSystemWatcher, QEasingCurve, QEvent, QPoint, QPropertyAnimation, QRectF, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (QAction, QColor, QDesktopServices, QKeySequence, QLinearGradient, QPainter,
                           QPainterPath, QFont, QFontMetrics, QPen, QPixmap, QShortcut)
from PySide6.QtWidgets import (QApplication, QCheckBox, QFileDialog, QFrame,
                               QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QDialog, QMainWindow, QMenu, QProgressBar, QPushButton,
                               QScrollArea, QSizeGrip, QStackedLayout, QStackedWidget, QToolButton, QVBoxLayout,
                               QWidget)

from . import theme as T
from .transfers import size_text, TRACK_LIMIT
from .core import (TRASH, SONG_EXTS, recycle_song, song_stamp, search_text, local_file, APP_NAME, LIBRARY_DIR,
                  FALLBACK_DIR, CoverWorker, DownloadQueue, Engine, Library,
                  LyricsWorker, Playlists, Recents, SearchPrepWorker, SearchWorker, SpotifyWorker, StreamTrack,
                  SuggestWorker, ThumbWorker, usable_lyrics, fmt_secs, fmt_total, js_runtimes,
                  cover_path, purge_stream_cache, save_preview, track_key)
from .widgets import (Backdrop, DownloadBadge, ControlRow, CoverPicker, ElideLabel, EmptyState, MiniSeek,
                     RowList, WindowedRows, SuggestPopup, TrackRow, Wordmark, act, cover, cover_raw,
                     label, pill, playlist_cover, rounded_rect)

from .full_player import NowPlayingView
from .studio import (button, HomePage, PlayerPanel, BottomPlayer, Sidebar, Tools, TAB_HOME, TAB_PLAYLISTS,
                    TAB_MEDIA, TAB_SEARCH)
from . import features as F, catalog
from .core import SoundCloudWorker, RemoteArt, entry_to_track, track_entry, _ident

def page_header(title, caption):
    """Big airy title + small spaced caption."""
    box = QVBoxLayout()
    box.setSpacing(4)
    box.addWidget(label(title, "display"))
    cap = label(caption.upper(), "caption", wrap=True, spacing=2.0)
    box.addWidget(cap)
    return box, cap


class DeleteDownloadsDialog(QDialog):
    """Confirm a frozen list of songs. Only the explicit red button starts removal."""
    def __init__(self, win, downloads, other, filtered):
        super().__init__(win, Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.win, self.downloads, self.other = win, downloads, other
        self.busy = False
        self.removed, self.failed = set(), []
        self.released = None
        self.setWindowTitle("Delete all downloads?")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setModal(True)
        self.setFixedWidth(424)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        card = QFrame()
        card.setObjectName("dialogCard")
        outer.addWidget(card)
        box = QVBoxLayout(card)
        box.setContentsMargins(26, 24, 26, 24)
        box.setSpacing(10)
        center = Qt.AlignmentFlag.AlignCenter
        icon = label("", "trashBadge", center)
        icon.setFixedSize(46, 46)
        icon.setPixmap(T.icon("trash", T.ACCENT_TEXT, 23).pixmap(23, 23))
        box.addWidget(icon, 0, Qt.AlignmentFlag.AlignHCenter)
        self.heading = label("Delete all downloads?", "removeHeading", center)
        box.addWidget(self.heading)
        self.warning = label("", "removeText", center, wrap=True)
        box.addWidget(self.warning)
        scope = "This includes songs hidden by your search. " if filtered else ""
        self.details = label(scope + "These songs will disappear from playlists until restored. Videos are unaffected.", "removeHint", center, wrap=True)
        box.addWidget(self.details)
        n = len(other)
        self.extra = QCheckBox(f"Include {n} other local audio file{'s' if n != 1 else ''}", card)
        self.extra.setObjectName("localAudioChoice")
        self.extra.setChecked(False)
        self.extra.setVisible(bool(n))
        self.extra.setCursor(Qt.CursorShape.PointingHandCursor)
        self.extra.setToolTip("Audio files Mzeka could not identify as downloads, including manually added songs.")
        box.addWidget(self.extra, 0, Qt.AlignmentFlag.AlignHCenter)
        self.progress = QProgressBar()
        self.progress.setFixedHeight(6)
        self.progress.setTextVisible(False)
        self.progress.hide()
        box.addWidget(self.progress)
        box.addSpacing(8)
        row = QHBoxLayout()
        row.setSpacing(12)
        self.cancel = pill("Cancel", "secondary", self.reject, 39)
        self.confirm = pill("Delete all", "confirmDelete", self.start, 39)
        self.confirm.setAutoDefault(False)
        self.confirm.setDefault(False)
        self.cancel.setDefault(True)
        row.addWidget(self.cancel, 1)
        row.addWidget(self.confirm, 1)
        box.addLayout(row)
        self.extra.toggled.connect(self.update_count)
        self.update_count()
        self.cancel.setFocus()

    def showEvent(self, event):
        super().showEvent(event)
        self.move(self.win.frameGeometry().center() - self.rect().center())

    def reject(self):
        if not self.busy:
            super().reject()

    def update_count(self):
        total = len(self.downloads) + (len(self.other) if self.extra.isChecked() else 0)
        if total:
            noun = "song" if total == 1 else "songs"
            self.warning.setText(f"{total} {noun} will move to the {TRASH}.")
            self.confirm.setText(f"Delete {total} {noun}")
        else:
            self.warning.setText("No downloads identified. Other local audio files are excluded unless you select them.")
            self.confirm.setText("Delete all")
        self.confirm.setEnabled(total > 0)

    def start(self):
        if self.busy or not self.confirm.isEnabled():
            return
        self.busy = True
        targets = dict(self.downloads)
        if self.extra.isChecked():
            targets.update(self.other)
        self.pending = iter(targets.items())
        self.extra.setEnabled(False)
        self.cancel.setEnabled(False)
        self.confirm.setEnabled(False)
        self.heading.setText(f"Moving songs to the {TRASH}…")
        self.progress.setRange(0, len(targets))
        self.progress.setValue(0)
        self.progress.show()
        QTimer.singleShot(0, self.process_next)

    def process_next(self):
        item = next(self.pending, None)
        if item is None:
            self.busy = False
            self.accept()
            return
        path, stamp = item
        state = self.win.engine.release_song(path) if song_stamp(path) == stamp else None
        if state:
            # Give the player time to release a file that was playing.
            QTimer.singleShot(100, lambda: self.move_one(path, stamp, state))
        else:
            self.move_one(path, stamp, None)

    def move_one(self, path, stamp, state):
        try:
            moved = recycle_song(path, stamp)
        except OSError:
            moved = False
        if moved:
            self.removed.add(path)
            if state:
                self.released = self.win.engine.current
        else:
            self.failed.append(path.name)
            if state:
                self.win.engine.restore_song(state)
        self.progress.setValue(self.progress.value() + 1)
        QTimer.singleShot(0, self.process_next)


class AllMediaPage(QWidget):
    """Every downloaded song. The three dots on a row open a menu (add to playlist, delete)."""

    def __init__(self, win):
        super().__init__()
        self.win, self.compact = win, False
        self.query, self.matches = "", []
        lay = QVBoxLayout(self)
        lay.setContentsMargins(2, 8, 2, 0)
        head = QHBoxLayout()
        titles, self.cap = page_header("All Medias", "")
        head.addLayout(titles, 1)
        self.delete_all = pill("Delete all downloads", "deleteAll", self.confirm_delete_all)
        self.delete_all.setIcon(T.icon("trash", T.ACCENT_TEXT, 16))
        self.delete_all.setIconSize(QSize(16, 16))
        self.delete_all.setAccessibleName("Delete all downloads")
        self.delete_all.setToolTip("Delete all downloaded songs")
        head.addWidget(self.delete_all, 0, Qt.AlignmentFlag.AlignBottom)
        head.addSpacing(6)
        self.btn_folder = pill("Open Folder", "secondary",
                               win.sidebar.open_folder)
        head.addWidget(self.btn_folder, 0, Qt.AlignmentFlag.AlignBottom)
        head.addSpacing(10)
        self.play_all = pill("Play All", "primary", lambda: self.play(0))
        head.addWidget(self.play_all, 0, Qt.AlignmentFlag.AlignBottom)
        lay.addLayout(head)
        actions=QHBoxLayout()
        self.import_btn=pill('Add from folder','secondary',lambda:F.scan(self),32)
        self.rescan=pill('Rescan','ghost',lambda:F.scan(self,True),32)
        self.sort_btn=pill('Sort','secondary',self.sort_menu,32)
        actions.addWidget(self.import_btn)
        actions.addWidget(self.rescan)
        actions.addStretch()
        actions.addWidget(self.sort_btn)
        lay.addLayout(actions)
        self.stack = QStackedLayout()
        self.rows = WindowedRows(60, self.make_row, reuse=self.bind_row)
        self.empty = EmptyState("No music yet", "Songs you download from the Search tab show up here. "
                                "You can also drop audio files into the library folder.")
        self.no_match = EmptyState("No matching media", "Try another title, artist, album or filename.")
        self.stack.addWidget(self.rows)
        self.stack.addWidget(self.empty)
        self.stack.addWidget(self.no_match)
        lay.addLayout(self.stack, 1)
        win.library.changed.connect(self.refresh)
        self.refresh()

    def sort_menu(self):
        lib=self.win.library
        def change(key):
            lib.catalog['sort_media']=key
            lib.persist()
            self.filter(self.query)
        menu=QMenu(self)
        F.sort_menu(menu,lib.catalog.get('sort_media','new'),change)
        menu.exec(self.sort_btn.mapToGlobal(QPoint(0,self.sort_btn.height())))
        menu.deleteLater()

    def set_compact(self, on):
        self.compact = on
        self.btn_folder.setVisible(not on)
        self.delete_all.setText("" if on else "Delete all downloads")
        self.delete_all.setFixedWidth(38 if on else 190)
        for r in self.rows.live.values():
            r.set_compact(on)

    def confirm_delete_all(self):
        lib = self.win.library
        lib.refresh()
        downloads, other = lib.song_groups()
        if not downloads and not other:
            return
        dialog = DeleteDownloadsDialog(self.win, downloads, other, bool(self.query.strip()))
        try:
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return
            self.win.lib_timer.stop()
            self.win.engine.prune_queue(dialog.removed, dialog.released)
            lib.finish_recycling(dialog.removed)
            if self.win.queue_open:
                self.win.bar.refresh_queue()
            for row in self.win.search.row_list:
                if row.note.toolTip() and Path(row.note.toolTip()) in dialog.removed:
                    row.note.setToolTip("")
                    row._reset()
            if dialog.failed:
                n = len(dialog.failed)
                failed = "\n".join(dialog.failed[:3])
                if n > 3:
                    failed += f"\n… and {n - 3} more"
                T.notify(self.win, "Some songs were skipped",
                         f"Moved {len(dialog.removed)} to the {TRASH}. {n} could not be moved. "
                         "Check whether the files changed or are in use.\n\n" + failed)
        finally:
            dialog.deleteLater()

    def refresh(self):
        lib = self.win.library
        self.delete_all.setEnabled(any(p.suffix.lower() in SONG_EXTS for p in lib.tracks))
        self.filter(self.query, reset_scroll=False, changed=True)

    def make_row(self, index):
        path = self.matches[index]
        lib = self.win.library
        title, artist = lib.names(path)
        row = TrackRow(path, index + 1, title, artist, lib.duration(path), lib)
        row.set_compact(self.compact)
        row.set_playing(path == self.win.engine.current)
        row.activated.connect(lambda: self.play_path(row.path))
        row.menu.connect(lambda pos: self.show_menu(row.path, pos))
        return row

    def bind_row(self, row, index):
        path = self.matches[index]
        lib = self.win.library
        row.bind(path, index + 1, *lib.names(path), lib.duration(path))
        row.set_compact(self.compact)
        row.set_playing(path == self.win.engine.current)

    def filter(self, query, reset_scroll=True, changed=False):
        self.query = query
        words = search_text(query).split()
        lib = self.win.library
        matches = lib.tracks
        if words:
            matches = []
            for path in lib.tracks:
                key = lib.search_key(path)
                if all(word in key for word in words):
                    matches.append(path)
        matches=catalog.sort_items(self.win,matches,lib.catalog.get('sort_media','new'))
        if changed or matches != self.matches:
            self.matches = matches
            self.rows.reset(len(matches), top=reset_scroll)
        n = len(self.matches)
        self.play_all.setVisible(bool(n))
        noun = "MATCH" if n == 1 else "MATCHES"
        self.cap.setText(f"{n} {noun}" if words else f"{n} ITEM{'S' if n != 1 else ''}")
        self.stack.setCurrentWidget(self.rows if n else self.no_match if words else self.empty)
        if reset_scroll:
            self.rows.verticalScrollBar().setValue(0)

    def play_path(self, path):
        if path in self.matches:
            self.play(self.matches.index(path))

    def play(self, i):
        if 0 <= i < len(self.matches):
            self.win.header_search.clearFocus()
            self.win.engine.play_queue(self.matches, i)

    def mark(self, current):
        for r in self.rows.live.values():
            r.set_playing(r.path == current)

    def show_menu(self, path, pos):
        m = QMenu(self)
        act(m, "Play", lambda: self.play_path(path))
        self.win.playlist_menu(m, path)
        m.addSeparator()
        title='Delete from Library…' if path.parent in (LIBRARY_DIR,FALLBACK_DIR) else 'Remove from Library…'
        act(m,title,lambda:self.win.delete_track(path))
        m.exec(pos)
        m.deleteLater()


class AddSongsDialog(QDialog):
    """Pick songs from your library to add to a playlist."""

    def __init__(self, parent, library, have):
        super().__init__(parent, Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setModal(True)
        self.setFixedSize(480, 560)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        card = QFrame()
        card.setObjectName("dialogCard")
        outer.addWidget(card)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(24, 22, 24, 20)
        lay.setSpacing(10)
        title = label("Add songs", "dialogTitle", Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(title)
        self.filter = QLineEdit()
        self.filter.setObjectName("search")
        self.filter.setFixedHeight(40)
        self.filter.setPlaceholderText("Search your library")
        self.filter.textChanged.connect(self._filter)
        lay.addWidget(self.filter)
        self.list = QListWidget()
        self.list.setObjectName("pick")
        for p in library.tracks:
            if track_entry(p) in have:
                continue
            name, artist = library.names(p)
            item = QListWidgetItem(f"{name}   ·   {artist}" if artist else name)
            item.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
            item.setCheckState(Qt.CheckState.Unchecked)
            item.setData(Qt.ItemDataRole.UserRole, p)
            self.list.addItem(item)
        if not self.list.count():
            self.list.addItem("Everything in your library is already in this playlist.")
        self.list.itemChanged.connect(self._count)
        lay.addWidget(self.list, 1)
        row = QHBoxLayout()
        row.setSpacing(10)
        cancel = pill("Cancel", "secondary", self.reject)
        self.ok = pill("Add", "primary", self.accept)
        self.ok.setEnabled(False)
        row.addWidget(cancel, 1)
        row.addWidget(self.ok, 1)
        lay.addLayout(row)

    def _filter(self, text):
        t = text.strip().lower()
        for i in range(self.list.count()):
            self.list.item(i).setHidden(bool(t) and t not in self.list.item(i).text().lower())

    def _count(self, _=None):
        n = len(self.chosen())
        self.ok.setEnabled(n > 0)
        self.ok.setText(f"Add {n} song{'s' if n != 1 else ''}" if n else "Add")

    def chosen(self):
        return [self.list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.list.count())
                if self.list.item(i).checkState() == Qt.CheckState.Checked]

    def showEvent(self, e):
        super().showEvent(e)
        if self.parent():
            self.move(self.parent().window().frameGeometry().center() - self.rect().center())


class PlaylistName(QWidget):
    """Fit a wide display face to the available space without expanding the window."""
    def __init__(self):
        super().__init__()
        self.text = ""
        self.setMinimumWidth(20)

    def set_full_text(self, text):
        self.text = text
        self.setAccessibleName(text)
        self.setToolTip(text)
        self.update()

    def paintEvent(self, event):
        if not self.text:
            return
        p = QPainter(self)
        font = self.font()
        font.setFamilies(T.FONT_FAMILIES)
        font.setWeight(QFont.Weight.DemiBold)
        font.setStretch(126)
        available = max(1, self.width()-4)
        size = min(124, int(self.height() * .96))
        minimum = min(size, 30)
        while True:
            font.setPixelSize(size)
            font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, -size * .046)
            fm = QFontMetrics(font)
            w = fm.horizontalAdvance(self.text)
            if size <= minimum or w <= available:
                break
            size = max(minimum, min(size - 1, int(size * available / w)))
        p.setPen(QColor("#eeeeee"))
        p.setFont(font)
        p.drawText(1, self.height()-fm.descent()-1,
                   fm.elidedText(self.text, Qt.TextElideMode.ElideRight, available))


def page_inset(width):
    # The main window already provides the outer gutter on the right.
    return min(30, int(width * .035)) if width >= 650 else 2


def page_top(height):
    return max(0, min(79, (height - 395) // 2))


def page_heading(title):
    heading = label(title, "pageHeading")
    font = heading.font()
    font.setFamilies(T.FONT_FAMILIES)
    font.setStretch(119)
    heading.setFont(font)
    return heading


class PlaylistTile(QPushButton):
    """A square cover and an elided title, with a single keyboard and mouse target."""
    def __init__(self, view, name):
        super().__init__(view.canvas)
        self.view, self.name = view, name
        self.art = None
        self.setAccessibleName(name)
        self.setToolTip(name)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.clicked.connect(lambda: view.win.open_playlist(name))

    def contextMenuEvent(self,event):
        page=self.view.win.lists
        if self.name==catalog.LIKED or page.order!='manual':
            return
        pls=page.win.playlists
        names=list(pls.data)
        i=names.index(self.name)
        def move(offset):
            names.insert(i+offset,names.pop(i))
            pls.data={n:pls.data[n] for n in names}
            pls._save()
        menu=QMenu(self)
        if i>1:
            act(menu,'Move earlier',lambda:move(-1))
        if i<len(names)-1:
            act(menu,'Move later',lambda:move(1))
        if menu.actions():
            menu.exec(event.globalPos())
        menu.deleteLater()

    def paintEvent(self, event):
        side = self.width()
        if self.art is None:
            pls = self.view.win.playlists
            self.art = playlist_cover(pls, self.name, pls.tracks(self.name, limit=4), 300, 14)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawPixmap(0, 0, side, side, self.art)
        font = self.font()
        font.setFamilies(T.FONT_FAMILIES)
        font.setPixelSize(20 if side >= 228 else 17)
        font.setWeight(QFont.Weight.DemiBold)
        font.setStretch(109)
        painter.setFont(font)
        painter.setPen(QColor(T.ACCENT_TEXT if self.underMouse() or self.hasFocus() else T.TEXT))
        metrics = QFontMetrics(font)
        text = metrics.elidedText(self.name, Qt.TextElideMode.ElideRight, side - 2)
        painter.drawText(0, side + 12 + metrics.ascent(), text)

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self.view.ensureWidgetVisible(self, 6, 8)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Enter, Qt.Key.Key_Return):
            self.click()
        else:
            super().keyPressEvent(event)


class PlaylistGrid(QScrollArea):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.tiles = []
        self.canvas = QWidget()
        self.setWidget(self.canvas)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setFrameShape(QFrame.Shape.NoFrame)

    def populate(self, names):
        # Preserve the user's place when coming back from a playlist or downloading a song.
        old = {tile.name: tile for tile in self.tiles}
        self.tiles = []
        for name in names:
            tile = old.pop(name, None)
            if tile is None:
                tile = PlaylistTile(self, name)
            else:
                tile.art = None
                tile.update()
            self.tiles.append(tile)
            tile.show()
        for tile in old.values():
            tile.hide()
            tile.deleteLater()
        for first, second in zip(self.tiles, self.tiles[1:]):
            QWidget.setTabOrder(first, second)
        self.arrange()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange()

    def arrange(self):
        # Leave the same gutter whether or not a scrollbar is visible.
        width = max(1, self.width() - self.verticalScrollBar().sizeHint().width())
        cols = 3 if width >= 645 else 2 if width >= 352 else 1
        gap = min(42, max(16, round(width * .038)))
        top = min(34, max(16, round(width * .033)))
        available = width - (cols - 1) * gap - 8
        if cols == 3:
            available -= max(0, min(width // 11, (width - 710) // 2))
        size = min(360, max(1, available // cols))
        stride = size + 46 + gap // 2
        for i, tile in enumerate(self.tiles):
            row, col = divmod(i, cols)
            tile.setGeometry(4 + col * (size + gap), top + row * stride, size, size + 44)
        rows = (len(self.tiles) + cols - 1) // cols
        self.canvas.setMinimumHeight(top + rows * stride)




class PlaylistsPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win, self.current, self.indices, self.paths = win, None, [], []
        self.compact, self.tiny, self.threads, self.n_remote = False, False, set(), 0
        self.shown_name = None
        self.body = v = QVBoxLayout(self)
        v.setContentsMargins(18, 3, 0, 0)
        v.setSpacing(0)
        titlebar = QHBoxLayout()
        titlebar.setSpacing(4)
        self.back = self._round("arrow-left", "Back to all playlists (Esc)", self.show_all)
        self.back.setIconSize(QSize(23, 23))
        self.back.setIcon(T.icon("arrow-left", T.TEXT, 23))
        titlebar.addWidget(self.back)
        self.pl_title = page_heading("Playlists")
        titlebar.addWidget(self.pl_title)
        titlebar.addStretch(1)
        self.order=win.library.catalog.get('sort_grid','recent')
        self.cloud=pill('SoundCloud','secondary',self.import_cloud,34)
        titlebar.addWidget(self.cloud)
        self.btn_import = pill("Import from Spotify", "ghost", self.import_spotify, 34)
        titlebar.addWidget(self.btn_import)
        self.create = self._round("plus", "New playlist", lambda: win.new_playlist())
        titlebar.addWidget(self.create)
        self.overview_menu = self._round("menu", "Sort and manage playlists", self.grid_menu)
        titlebar.addWidget(self.overview_menu)
        v.addLayout(titlebar)
        self.rule = QFrame()
        self.rule.setFixedHeight(1)
        self.rule.setObjectName("playlistRule")
        v.addWidget(self.rule)
        self.header_gap = QWidget()
        self.header_gap.setFixedHeight(12)
        v.addWidget(self.header_gap)

        self.album = QWidget()
        head = QHBoxLayout(self.album)
        head.setContentsMargins(0, 0, 0, 0)
        head.setSpacing(22)
        self.picker = CoverPicker(220, 12)
        self.picker.clicked.connect(self.change_cover)
        self.picker.menu_requested.connect(self.more_menu)
        head.addWidget(self.picker)
        labels = QVBoxLayout()
        labels.setContentsMargins(0, 0, 0, 4)
        labels.setSpacing(4)
        self.name_lbl = PlaylistName()
        self.cap = label("", "playlistStats")
        labels.addStretch(1)
        labels.addWidget(self.name_lbl)
        labels.addWidget(self.cap)
        head.addLayout(labels, 1)
        v.addWidget(self.album)

        self.actions = QWidget()
        controls = QVBoxLayout(self.actions)
        controls.setContentsMargins(0, 21, 0, 2)
        controls.setSpacing(7)
        divider = QFrame()
        divider.setObjectName("playlistRule")
        divider.setFixedHeight(1)
        controls.addWidget(divider)
        bar = QHBoxLayout()
        bar.setSpacing(4)
        self.btn_add = pill("Add", "addTrack", self.add_songs, 34)
        self.btn_add.setToolTip("Add songs from your library")
        bar.addWidget(self.btn_add)
        bar.addStretch(1)
        self.btn_dl = self._round("download", "Download playlist", self.download_all)
        bar.addWidget(self.btn_dl)
        self.filter = QLineEdit()
        self.filter.setObjectName("search")
        self.filter.setPlaceholderText("Search this playlist")
        self.filter.setMaximumWidth(264)
        self.filter.setMinimumWidth(60)
        self.filter.setFixedHeight(34)
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(self.filter_rows)
        self.filter.hide()
        bar.addWidget(self.filter)
        self.btn_search = self._round("search", "Search this playlist (Ctrl+F)", self.toggle_filter)
        self.btn_more = self._round("menu", "Playlist options and sorting", self.more_menu)
        bar.addWidget(self.btn_search)
        bar.addWidget(self.btn_more)
        controls.addLayout(bar)
        v.addWidget(self.actions)
        self.dl_box = QWidget()
        dl = QHBoxLayout(self.dl_box)
        dl.setContentsMargins(0, 0, 0, 6)
        dl.setSpacing(10)
        self.dl_bar = QProgressBar()
        self.dl_bar.setRange(0, 100)
        self.dl_bar.setFixedSize(100, 4)
        self.dl_bar.setTextVisible(False)
        self.dl_lbl = ElideLabel("", "trackMeta")
        dl.addWidget(self.dl_bar)
        dl.addWidget(self.dl_lbl, 1)
        self.dl_cancel = pill("Cancel waiting", "ghost", win.downloads.cancel, 28)
        self.dl_cancel.setToolTip("Remove waiting tracks and let active downloads finish")
        dl.addWidget(self.dl_cancel)
        v.addWidget(self.dl_box)
        self.dl_box.setVisible(win.downloads.running)
        win.downloads.changed.connect(self._dl_progress)

        self.stack = QStackedLayout()
        self.rows = WindowedRows(54, self.make_row, reuse=self.bind_row)
        self.empty = EmptyState()
        self.stack.addWidget(self.rows)
        self.stack.addWidget(self.empty)
        self.grid = PlaylistGrid(win)
        self.stack.addWidget(self.grid)
        self.welcome = QWidget()
        box = QVBoxLayout(self.welcome)
        box.addStretch(2)
        icon = QLabel()
        icon.setPixmap(T.icon("list", T.MUTED_BRIGHT, 36).pixmap(36,36))
        box.addWidget(icon, 0, Qt.AlignmentFlag.AlignCenter)
        box.addSpacing(8)
        box.addWidget(label("No playlists yet", "emptyTitle", Qt.AlignmentFlag.AlignCenter))
        box.addSpacing(10)
        box.addWidget(pill("New playlist", "primary", lambda: win.new_playlist()), 0,
                      Qt.AlignmentFlag.AlignHCenter)
        box.addStretch(3)
        self.stack.addWidget(self.welcome)
        v.addLayout(self.stack, 1)
        win.playlists.changed.connect(self.reload)
        win.library.changed.connect(self.show_playlist)
        win.recents.playlist_changed.connect(self._recent_order)
        self.reload()

    @staticmethod
    def _round(name, tip, slot):
        b = QToolButton()
        b.setObjectName("ctlSm")
        b.setFixedSize(34, 34)
        b.setIconSize(QSize(18, 18))
        b.setIcon(T.icon(name, T.MUTED_BRIGHT, 18))
        b.setToolTip(tip)
        b.setAccessibleName(tip)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.clicked.connect(lambda: slot())
        return b

    def set_layout(self, compact, tiny):
        self.compact, self.tiny = compact, tiny
        if self.btn_import.isEnabled():
            self._reset_import_button()
        self.adjust_header()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.adjust_header()

    def adjust_header(self):
        w, h = self.width(), self.height()
        inset = page_inset(w)
        top = max(0, min(34, (h-455)//5))
        if self.current is None:
            self.body.setContentsMargins(inset, page_top(h), 0, 0)
        else:
            self.body.setContentsMargins(inset, top, int(inset*1.9), 0)
        side = max(90, min(288, int(w*.26), int(h*.39 + max(0, min(h*.05, (h - 450)*.31)))))
        if self.picker.width() != side:
            self.picker.set_size(side)
            self.album.setFixedHeight(side)
            self.name_lbl.setFixedHeight(max(46, int(side*.61)))
            self.update_cover()
        self.album.layout().setSpacing(12 if w < 570 else 23)
        self.pl_title.setFixedHeight(38 if h < 460 else 54)
        self.pl_title.setStyleSheet(f"font-size: {24 if w < 600 else 34}px;")
        self.actions.layout().setContentsMargins(0, 10 if h < 480 else 25, 0, 2)

    def update_cover(self):
        if self.current in self.win.playlists.data:
            pls = self.win.playlists
            self.picker.set_pixmap(playlist_cover(pls, self.current, pls.tracks(self.current, limit=4),
                                                  self.picker.width(), 12))

    def show_all(self):
        self.current = None
        self.reload()

    def grid_menu(self):
        m = QMenu(self)
        act(m, "New playlist…", self.create.click)
        if self.btn_import.isEnabled():
            act(m, "Import from Spotify…", self.btn_import.click)
        act(m,'Import from SoundCloud…',self.cloud.click)
        m.addSeparator()
        F.sort_menu(m,self.order,self.sort_grid,True)
        m.exec(self.overview_menu.mapToGlobal(QPoint(0, self.overview_menu.height())))
        m.deleteLater()

    def sort_grid(self, mode):
        self.order=mode
        self.win.library.catalog['sort_grid']=mode
        self.win.library.persist()
        self.fill_grid()
        self.grid.verticalScrollBar().setValue(0)

    def _recent_order(self):
        if self.current is None and self.isVisible() and self.order == "recent":
            self.fill_grid()

    def fill_grid(self):
        data = self.win.playlists.data
        names=catalog.sort_items(self.win,[n for n in data if n!=catalog.LIKED],self.order,grid=True)
        names.insert(0,catalog.LIKED)
        self.pl_title.setText('Playlists')
        self.grid.populate(names)
        self.stack.setCurrentWidget(self.grid if names else self.welcome)

    def toggle_filter(self):
        if self.filter.isVisible():
            self.close_filter()
        else:
            self.focus_filter()

    def focus_filter(self):
        if self.current is None:
            return
        self.filter.show()
        self.filter.setFocus()
        self.filter.selectAll()
        self.btn_search.setIcon(T.icon("x", T.TEXT, 16))
        self.btn_search.setToolTip("Close search (Esc)")

    def close_filter(self):
        self.filter.clear()
        self.filter.hide()
        self.btn_search.setIcon(T.icon("search", T.MUTED_BRIGHT, 18))
        self.btn_search.setToolTip("Search this playlist (Ctrl+F)")

    def reload(self):
        data = self.win.playlists.data
        if self.current not in data:
            self.current = None
        self.show_playlist()

    def _sorted(self, tracks, key):
        return catalog.sort_items(self.win,tracks,key,playlist=True)

    def show_playlist(self):
        name = self.current
        has = name is not None and name in self.win.playlists.data
        if self.shown_name != name:
            self.close_filter()
            self.shown_name = name
            self.rows.verticalScrollBar().setValue(0)
        self.album.setVisible(has)
        self.actions.setVisible(has)
        self.back.setVisible(has)
        self.rule.setVisible(not has)
        self.header_gap.setVisible(has)
        self.overview_menu.setVisible(not has)
        self.btn_import.setVisible(has or not self.btn_import.isEnabled())
        self.adjust_header()
        self.indices, self.paths = [], []
        if not has:
            self.rows.reset(0)
            self.fill_grid()
            return
        self.pl_title.setText("Playlists")
        pls, lib = self.win.playlists, self.win.library
        original = pls.tracks(name)
        self.paths = tracks = self._sorted(original, pls.sort_for(name))
        self.n_remote = sum(isinstance(t, StreamTrack) and not lib.saved_path(t,cached_only=True) for t in tracks)
        self.btn_dl.setVisible(self.n_remote > 0)
        self.btn_dl.setToolTip(f"Download {self.n_remote} songs")
        self.name_lbl.set_full_text(name)
        n = len(tracks)
        seconds = sum(lib.known_duration(t) or 0 for t in tracks)
        self.cap.setText(f"{n} item{'s' if n != 1 else ''}" + (f"  ·  {fmt_total(seconds)}" if seconds else ""))
        self.update_cover()
        self._search_keys = None
        self.filter_rows()

    def make_row(self, index):
        i = self.indices[index]
        path = self.paths[i]
        lib = self.win.library
        title, artist = lib.names(path)
        row = TrackRow(path, i + 1, title, artist, lib.duration(path), lib, playlist=True)
        row.set_playing(path == self.win.engine.current)
        row.activated.connect(lambda: self.play(row.number - 1))
        row.download.connect(self.download_track)
        row.show_transfer(self.win.downloads.status.get(getattr(path, "key", None)))
        row.menu.connect(lambda pos: self.show_menu(row.number - 1, pos))
        return row

    def bind_row(self, row, index):
        i = self.indices[index]
        path, lib = self.paths[i], self.win.library
        row.bind(path, i + 1, *lib.names(path), lib.duration(path))
        row.show_transfer(self.win.downloads.status.get(getattr(path, "key", None)))
        row.set_playing(path == self.win.engine.current)

    def filter_rows(self, *_):
        if self.current is None:
            return
        words = self.filter.text().casefold().split()
        if words:
            if self._search_keys is None:
                self._search_keys = [" ".join(self.win.library.fast_names(t)).casefold() for t in self.paths]
            self.indices = [j for j, key in enumerate(self._search_keys) if all(w in key for w in words)]
        else:
            self.indices = range(len(self.paths))
        self.rows.reset(len(self.indices))
        if not self.indices:
            if self.paths:
                self.empty.set("No matching songs", "Try a different song or artist.")
            else:
                self.empty.set("This playlist is empty", "Choose Add to pick songs from your library.")
        self.stack.setCurrentWidget(self.rows if self.indices else self.empty)

    def play(self, i=None):
        indices = self.indices
        if not indices or (i is not None and i not in indices):
            return
        queue = [self.paths[j] for j in indices]
        catalog.record(self.win.library,self.current,playlist=True)
        self.win.recents.playlist_played(self.current)
        self.filter.clearFocus()
        self.win.engine.play_queue(queue, indices.index(i) if i is not None else 0)

    def mark(self, current):
        for r in self.rows.live.values():
            r.set_playing(r.path == current)

    def show_menu(self, i, pos):
        track = self.paths[i]
        m = QMenu(self)
        act(m, "Play", lambda: self.play(i))
        if isinstance(track, StreamTrack) and not self.win.library.saved_path(track,cached_only=True):
            act(m, "Download…", lambda: self.download_track(track))
        ident=_ident(track_entry(track))
        pls=self.win.playlists
        if pls.sort_for(self.current) in ('manual','added'):
            entries=pls.data[self.current]
            idx=next((j for j,t in enumerate(entries) if _ident(t)==ident),None)
            if idx is not None:
                def shift(offset):
                    entries.insert(idx+offset,entries.pop(idx))
                    pls._save()
                if idx>0:
                    act(m,'Move up',lambda:shift(-1))
                if idx+1<len(entries):
                    act(m,'Move down',lambda:shift(1))
        act(m,'Remove from Playlist',lambda:pls.remove(self.current,ident))
        self.win.playlist_menu(m, track)
        m.exec(pos)
        m.deleteLater()

    # -- sort + "more" menus
    def _add_sort_actions(self, menu):
        cur = self.win.playlists.sort_for(self.current)
        F.sort_menu(menu,cur,lambda key:self.win.playlists.set_sort(self.current,key),True)

    def more_menu(self, pos=None):
        if self.current is None:
            return
        m = QMenu(self)
        if self.paths:
            act(m, "Play", self.play)
            for name, action, enabled in (("Shuffle", self.win.engine.toggle_shuffle, self.win.engine.shuffle),
                                          ("Repeat", self.win.engine.cycle_repeat, self.win.engine.repeat)):
                option = act(m, name + (" one" if enabled == 2 else ""), action)
                option.setCheckable(True)
                option.setChecked(bool(enabled))
            self._add_sort_actions(m.addMenu("Sort by"))
            m.addSeparator()
        act(m, "Add songs…", self.add_songs)
        if self.n_remote:
            act(m, f"Download all ({self.n_remote})", self.download_all)
        act(m, "Change cover…", self.change_cover)
        if self.win.playlists.cover_for(self.current):
            act(m, "Remove cover", lambda: self.win.playlists.clear_cover(self.current))
        if self.current!=catalog.LIKED:
            m.addSeparator()
            act(m,"Rename…",self.rename)
            act(m,"Delete playlist…",self.delete)
        m.exec(pos or self.btn_more.mapToGlobal(QPoint(0, self.btn_more.height())))
        m.deleteLater()

    def add_songs(self):
        if self.current is None:
            return
        have={track_entry(p) for p in self.paths if not isinstance(p,StreamTrack)}
        dlg = AddSongsDialog(self.win, self.win.library, have)
        if dlg.exec() and dlg.chosen():
            self.win.playlists.add_many(self.current, dlg.chosen())

    def download_track(self, track):
        if isinstance(track, StreamTrack) and not self.win.library.saved_path(track,cached_only=True):
            self.win.choose_download([track])

    def download_all(self):
        if self.current is not None:
            self.win.choose_download(self.win.playlists.remote_tracks(self.current))

    def _dl_progress(self):
        q = self.win.downloads
        self.dl_box.setVisible(q.running)
        if q.running:
            self.dl_cancel.setVisible(bool(q.items))
            self.dl_bar.setValue(int(100 * (q.ok + q.bad) / q.total))
            self.dl_lbl.set_full_text(q.summary())
        for row in self.rows.live.values():
            state = q.status.get(row.path.key) if isinstance(row.path, StreamTrack) else None
            row.show_transfer(state)

    def change_cover(self):
        if self.current is None:
            return
        path, _ = QFileDialog.getOpenFileName(self.win, "Choose a picture for this playlist", "",
                                              "Images (*.png *.jpg *.jpeg *.webp *.bmp)")
        if path and not self.win.playlists.set_cover(self.current, path):
            T.notify(self.win, "Couldn’t use that image", "Pick a PNG, JPG or WEBP picture.")

    def rename(self):
        new = T.ask_text(self.win, "Rename Playlist", "", self.current)
        if new and new != self.current:
            old, self.current = self.current, new
            if not self.win.playlists.rename(old, new):
                self.current = old
                T.notify(self.win, "Name already used", "Pick a different name.")

    def delete(self):
        if T.confirm(self.win, "Delete Playlist?", f"“{self.current}” will be removed. "
                     "Your songs stay in the library."):
            self.win.playlists.delete(self.current)

    def import_cloud(self):
        target=self.current
        help_text=f'Add tracks to “{target}”.' if target else 'Create a playlist from a public track or playlist.'
        link=T.ask_text(self.win,'Import from SoundCloud',help_text,'',ok='Import',
                        placeholder='https://soundcloud.com/…')
        if not link:
            return
        self.cloud.setEnabled(False)
        self.cloud.setText('Importing…')
        def reset():
            self.cloud.setEnabled(True)
            self.cloud.setText('SoundCloud')
        def done(name,entries):
            reset()
            pls=self.win.playlists
            tracks=[entry_to_track(e) for e in entries]
            if target in pls.data:
                pls.add_many(target,tracks)
                final=target
            else:
                final=pls.import_playlist(name,entries)
            self.win.open_playlist(final)
            art=RemoteArt(tracks)
            self.win.keep(art)
            art.got.connect(self.win.cover_ready)
            art.start()
        worker=SoundCloudWorker(link)
        worker.done.connect(done)
        worker.failed.connect(lambda msg:(reset(),T.notify(self.win,'SoundCloud import',msg)))
        self.win.keep(worker)
        worker.start()

    # -- Spotify import
    def import_spotify(self):
        link = T.ask_text(self.win, "Import from Spotify", "Paste the link of a public playlist or album.",
                          "", ok="Import", placeholder="https://open.spotify.com/playlist/…")
        if not link:
            return
        self.btn_import.show()
        self.btn_import.setEnabled(False)
        self.btn_import.setText("Importing…")
        w = SpotifyWorker(link)
        w.done.connect(self._imported)
        w.failed.connect(self._import_failed)
        self.threads.add(w)
        w.finished.connect(lambda: self.threads.discard(w))
        w.start()

    def _reset_import_button(self):
        self.btn_import.setVisible(self.current is not None)
        self.btn_import.setEnabled(True)
        self.btn_import.setText("Import" if self.tiny else "Import from Spotify")

    def _imported(self, name, entries):
        self._reset_import_button()
        final = self.win.playlists.import_playlist(name, entries)
        if self.isVisible():
            self.win.open_playlist(final)
        else:
            self.reload()
        msg = f"“{final}” now has {len(entries)} songs. They are matched and streamed when you play them."
        if len(entries) >= 50:
            msg += " Spotify only shares the first part of big playlists."
        T.notify(self.win, "Playlist imported", msg)

    def _import_failed(self, msg):
        self._reset_import_button()
        T.notify(self.win, "Couldn’t import", msg)


DownloadPanel=F.DownloadPanel

class FormatPicker(QDialog):
    """Choosing a format is the only action that starts a download."""
    def __init__(self, win, tracks, wav_only=False):
        super().__init__(win, Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setWindowTitle("Choose a format")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.kind = None
        self.setFixedWidth(min(406, win.width() - 36))
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        panel = QFrame()
        panel.setObjectName("dialogCard")
        box.addWidget(panel)
        v = QVBoxLayout(panel)
        v.setContentsMargins(22, 18, 22, 22)
        v.setSpacing(10)
        header = QHBoxLayout()
        header.addWidget(label("Choose a format", "removeHeading"), 1)
        self.close_btn = button("x", "Cancel download", self.reject, 30)
        header.addWidget(self.close_btn)
        v.addLayout(header)
        text = tracks[0].title if len(tracks) == 1 else f"{len(tracks)} tracks from this playlist"
        v.addWidget(ElideLabel(text, "removeHint"))
        v.addSpacing(6)
        self.choices = {}
        for kind, title, icon in (
            ("mp3", "Original MP3 or 320 kbps conversion", "music"),
            ("wav", "Uncompressed audio · Larger file", "wav"),
            ("mp4", "Best available video and audio", "video"),
        ):
            if wav_only and kind != "wav":
                continue
            if kind=='mp4' and any(t.url for t in tracks):
                title='Audio only for SoundCloud tracks'
            choice = QPushButton()
            if kind == "wav":
                if wav_only:
                    title = "Save a separate uncompressed copy"
                choice.setToolTip("Uses the best available source at its original sample rate.\n"
                                  "WAV cannot restore detail lost to earlier compression.")
            choice.setObjectName("formatChoice")
            choice.setAutoDefault(False)
            choice.setFixedHeight(70)
            choice.setCursor(Qt.CursorShape.PointingHandCursor)
            choice.setAccessibleName(f"Download {kind.upper()} · {title}")
            row = QHBoxLayout(choice)
            row.setContentsMargins(14, 0, 14, 0)
            row.setSpacing(12)
            glyph = label("", "formatIcon", Qt.AlignmentFlag.AlignCenter)
            glyph.setFixedSize(40, 40)
            glyph.setPixmap(T.icon(icon, T.ACCENT_TEXT, 21).pixmap(21, 21))
            row.addWidget(glyph)
            words = QVBoxLayout()
            words.setSpacing(2)
            words.addStretch()
            words.addWidget(label(kind.upper(), "formatName"))
            words.addWidget(label(title, "removeHint"))
            words.addStretch()
            row.addLayout(words, 1)
            arrow = QLabel()
            arrow.setPixmap(T.icon("next-option", T.MUTED_BRIGHT, 17).pixmap(17, 17))
            row.addWidget(arrow)
            for child in choice.findChildren(QLabel):
                child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            choice.clicked.connect(lambda checked=False, k=kind: self.select(k))
            self.choices[kind] = choice
            v.addWidget(choice)
        self.close_btn.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.close_btn.setFocus()

    def showEvent(self, event):
        super().showEvent(event)
        self.move(self.parent().frameGeometry().center() - self.rect().center())

    def select(self, kind):
        self.kind = kind
        self.accept()


class ResultRow(QFrame):
    play = Signal()
    download = Signal()
    add_song = Signal()
    menu = Signal(object)

    def __init__(self, item, library, track):
        super().__init__()
        self.item, self.track = item, track
        self.playing = False
        self.reset_note = QTimer(self)
        self.reset_note.setSingleShot(True)
        self.reset_note.timeout.connect(self._reset)
        self.setObjectName("trackRow")
        self.layout_row = h = QHBoxLayout(self)
        self.thumb = label("", "thumb", Qt.AlignmentFlag.AlignCenter)
        self.thumb.setAccessibleName("Cover for " + track.title)
        h.addWidget(self.thumb)
        self.pix = QPixmap()
        col = QVBoxLayout()
        col.setSpacing(4)
        col.addStretch(1)
        self.title = ElideLabel(track.title, "trackTitle")
        col.addWidget(self.title)
        self.meta = " · ".join(x for x in (track.channel, fmt_secs(track.duration) if track.duration else "") if x)
        self.status = ElideLabel(self.meta, "trackMeta")
        col.addWidget(self.status)
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setFixedHeight(3)
        self.bar.setMaximumWidth(450)
        self.bar.setTextVisible(False)
        self.bar.hide()
        col.addWidget(self.bar)
        col.addStretch(1)
        h.addLayout(col, 1)
        self.badge = DownloadBadge(library, track, cached_only=True)
        h.addWidget(self.badge)
        self.actions = QHBoxLayout()
        self.play_button = button("play", "Play now", self.play.emit, 32, 14)
        self.play_button.setObjectName("roundBtn")
        self.play_button.setIcon(T.icon("play", "#ffffff", 14))
        self.add_button = button("list-add", "Add to playlist", self.add_song.emit, 34, 20)
        self.download_button = button("download", "Download", self.download.emit, 34, 19)
        self.actions.addWidget(self.play_button)
        for action in (self.add_button, self.download_button):
            action.setObjectName("songTool")
            self.actions.addWidget(action)
        self.actions.addWidget(F.Heart(library,track))
        more=button('more','More',lambda:self.menu.emit(more.mapToGlobal(QPoint(0,more.height()))),30,17)
        self.actions.addWidget(more)
        h.addLayout(self.actions)
        self.set_compact(False)

    def set_compact(self, compact):
        self.setFixedHeight(72 if compact else 88)
        self.layout_row.setContentsMargins(4 if compact else 8, 0, 4 if compact else 12, 0)
        self.layout_row.setSpacing(8 if compact else 15)
        self.actions.setSpacing(3 if compact else 9)
        self.thumb.setFixedSize(50 if compact else 112, 50 if compact else 63)
        self.paint_thumb()

    def set_playing(self, on):
        if self.playing != on:
            self.playing = on
            self.title.setProperty("playing", on)
            self.title.style().unpolish(self.title)
            self.title.style().polish(self.title)

    def paint_thumb(self):
        if self.pix.isNull():
            self.thumb.setPixmap(T.icon("music", T.MUTED, 21).pixmap(21, 21))
        else:
            self.thumb.setPixmap(rounded_rect(self.pix, self.thumb.width(), self.thumb.height(), 8))

    def set_thumb(self, data):
        pix = QPixmap()
        if pix.loadFromData(data):
            self.pix = pix
            self.track.thumb = data
            self.paint_thumb()

    def show_transfer(self, state):
        if state is None:
            if not self.download_button.isEnabled():
                self.bar.hide()
                self.download_button.setEnabled(True)
                self._reset()
            return
        self.reset_note.stop()
        self.download_button.setEnabled(False)
        self.bar.setVisible(state.percent is not None)
        self.bar.setValue(state.percent or 0)
        message = state.line()
        if self.status._full != message:
            self.status.set_full_text(message)

    def finish(self, path):
        self.bar.hide()
        message = "Saved to All Medias"
        try:
            message += "  ·  " + size_text(Path(path).stat().st_size)
        except OSError:
            pass
        self.status.set_full_text(message)
        self.status.setToolTip(path)
        self.download_button.setEnabled(True)
        self.reset_note.start(2500)

    def fail(self, message):
        self.bar.hide()
        self.download_button.setEnabled(True)
        self.status.set_full_text("Download failed")
        self.status.setToolTip(message)
        self.reset_note.start(2500)

    def _reset(self):
        if self.download_button.isEnabled():
            self.status.set_full_text(self.meta)

    def mouseDoubleClickEvent(self, e):
        self.play.emit()

    def contextMenuEvent(self, e):
        self.menu.emit(e.globalPos())


def search_field(prompt):
    """Use the same controls on Home and Search / Browse, with independent queries."""
    field = QLineEdit()
    field.setObjectName("search")
    field.setFixedHeight(46)
    field.setPlaceholderText(prompt)
    field.setAccessibleName(prompt)
    field.addAction(T.icon("search", T.MUTED, 18), QLineEdit.ActionPosition.LeadingPosition)
    field.setClearButtonEnabled(True)
    return field


class SearchPage(QWidget):
    """Search as you type: suggestions drop down under the box and results update by themselves."""

    def __init__(self, win):
        super().__init__()
        self.win, self.gen, self.sug_seq, self.threads = win, 0, 0, set()
        self.row_list, self.tracks, self.by_id, self.compact, self._quiet = [], [], {}, False, False
        self._results = OrderedDict()
        self._covers = OrderedDict()
        self._searching = {}
        self._thumb_job = None
        self._preparing = False
        win.library.changed.connect(self.prepare)
        win.downloads.changed.connect(self.update_downloads)
        self.body = lay = QVBoxLayout(self)
        lay.setSpacing(4)
        self.heading = page_heading("Search")
        lay.addWidget(self.heading)
        self.input = search_field("Search for anything")
        self.input.textChanged.connect(self._typed)
        self.input.returnPressed.connect(self._enter)
        lay.addWidget(self.input)
        self.stack = QStackedLayout()
        self.blank = QWidget()
        self.empty = EmptyState()
        self.rows = RowList()
        self.stack.addWidget(self.blank)
        self.stack.addWidget(self.empty)
        self.stack.addWidget(self.rows)
        lay.addLayout(self.stack, 1)
        self.popup = SuggestPopup(win.root)
        self.popup.picked.connect(self._pick)
        self.suggest_timer = QTimer(self)
        self.suggest_timer.setSingleShot(True)
        self.suggest_timer.setInterval(160)
        self.suggest_timer.timeout.connect(self._fetch_suggestions)
        self.live_timer = QTimer(self)
        self.live_timer.setSingleShot(True)
        self.live_timer.setInterval(320)
        self.live_timer.timeout.connect(lambda: self.run(live=not self._quiet))
        QApplication.instance().installEventFilter(self)       # click anywhere else closes the suggestions

    def showEvent(self, event):
        super().showEvent(event)
        self.prepare()

    def prepare(self):
        lib = self.win.library
        if not self.isVisible() or self._preparing or getattr(self.win,'_index_worker',None):
            return
        if not lib.missing_source_tags():
            lib.index_sources({}, {})
            return
        self._preparing = True
        worker = SearchPrepWorker(lib)
        worker.ready.connect(self.prepared)
        self.keep(worker)
        worker.start()

    def prepared(self, versions, sources):
        self._preparing = False
        lib = self.win.library
        lib.index_sources(versions, sources)
        if lib.missing_source_tags():
            self.prepare()
        local_art = []
        for row in self.row_list:
            row.badge.refresh()
            path = lib.saved_path(row.track, cached_only=True)
            if path and row.pix.isNull():
                local_art.append((row.track.id, [cover_path(path)], ()))
        if local_art:
            loader = ThumbWorker(local_art)
            loader.got.connect(self.on_thumb)
            self.keep(loader)
            loader.start()

    def set_compact(self, on):
        if self.compact != on:
            self.compact = on
            for row in self.row_list:
                row.set_compact(on)

    def keep(self, worker):
        self.threads.add(worker)
        worker.finished.connect(lambda: self.threads.discard(worker))

    def eventFilter(self, obj, ev):
        t = ev.type()
        if obj is self.input and t == QEvent.Type.KeyPress and self.popup.isVisible():
            k = ev.key()
            if k == Qt.Key.Key_Down:
                self.popup.move_selection(1)
                return True
            if k == Qt.Key.Key_Up:
                self.popup.move_selection(-1)
                return True
            if k == Qt.Key.Key_Escape:
                self.popup.hide()
                return True
        elif t == QEvent.Type.MouseButtonPress and self.popup.isVisible():
            if not self.popup.rect().contains(self.popup.mapFromGlobal(ev.globalPosition().toPoint())):
                self.popup.hide()
        return False

    def resizeEvent(self, e):
        super().resizeEvent(e)
        w, h = self.width(), self.height()
        self.body.setContentsMargins(page_inset(w), page_top(h), 0, 0)
        self.heading.setFixedHeight(38 if h < 460 else 54)
        self.heading.setStyleSheet(f"font-size: {24 if w < 600 else 34}px;")
        self.set_compact(w - page_inset(w) < 610)
        self.popup.hide()

    # -- typing
    def _typed(self, text):
        q = text.strip()
        self._quiet = False
        self.sug_seq += 1
        self.gen += 1
        if q and self.win.stack.currentWidget() is not self:
            self.win.sidebar.select(TAB_SEARCH)
        self.suggest_timer.stop()
        self.live_timer.stop()
        self.popup.hide()
        if len(q) < 2:
            self._reset()
            return
        key = q.casefold()
        if key in self._results and monotonic() - self._results[key][0] < 300:
            self.live_timer.start(100)
        else:
            self.suggest_timer.start()
            self.live_timer.start(320)

    def _reset(self):
        self.gen += 1                                   # forget any search still running
        self.rows.clear()
        self.row_list, self.tracks, self.by_id = [], [], {}
        self.stack.setCurrentWidget(self.blank)

    def _fetch_suggestions(self):
        self.sug_seq += 1
        w = SuggestWorker(self.sug_seq, self.input.text().strip())
        w.done.connect(self._suggestions)
        self.keep(w)
        w.start()

    def _suggestions(self, seq, items):
        if seq != self.sug_seq or self._quiet or not self.input.hasFocus():
            return
        pos = self.input.mapTo(self.win.root, QPoint(0, self.input.height() + 6))
        self.popup.show_items(items[:8], pos, self.input.width())

    def _enter(self):
        sel = self.popup.selected_text() if self.popup.isVisible() else None
        if sel:
            self._pick(sel)
        else:
            self.run()

    def _pick(self, text):
        self.input.blockSignals(True)
        self.input.setText(text)
        self.input.blockSignals(False)
        self.run()

    # -- searching
    def run(self, live=False):
        q = self.input.text().strip()
        if len(q) < 2:
            return
        if self.win.stack.currentWidget() is not self:
            self.win.sidebar.select(TAB_SEARCH)
        if not live:                                    # Enter / picked suggestion: search right now
            self._quiet = True
            self.popup.hide()
            self.suggest_timer.stop()
            self.live_timer.stop()
        self.gen += 1
        gen = self.gen
        if not live or not self.row_list:               # live searches keep the old results until new ones arrive
            self.empty.set("Searching…", f"Looking for “{q}”.")
            self.stack.setCurrentWidget(self.empty)
        key = q.casefold()
        cached = self._results.get(key)
        if cached and monotonic() - cached[0] < 300:
            self._results.move_to_end(key)
            self.show_results(cached[1], gen)
            return
        if key in self._searching:
            # Enter while a live lookup is running should reuse that request.
            w = self._searching[key]
            w.generation, w.live = gen, live
            return
        if len(self._searching) >= 2:
            # Stay responsive while obsolete network calls finish.
            self.live_timer.start(100)
            return
        w = SearchWorker(q)
        self._searching[key] = w
        w.generation, w.live = gen, live
        w.done.connect(self.search_ready)
        w.failed.connect(self.search_failed)
        self.keep(w)
        w.start()

    def search_ready(self, items):
        w = self.sender()
        key = w.query.casefold()
        self._searching.pop(key, None)
        if items:
            self._results[key] = (monotonic(), items)
            self._results.move_to_end(key)
            while len(self._results) > 18:
                self._results.popitem(last=False)
        self.show_results(items, w.generation)

    def search_failed(self, message):
        w = self.sender()
        self._searching.pop(w.query.casefold(), None)
        self.fail(message, w.generation, w.live)

    def fail(self, msg, gen, live=False):
        if gen != self.gen:
            return
        tip = "" if js_runtimes() else " Check that the runtime is installed and restart Mzeka."
        self.empty.set("Couldn’t search", (msg or "Check your internet connection and try again.") + tip)
        self.stack.setCurrentWidget(self.empty)

    def show_results(self, items, gen):
        if gen != self.gen:
            return
        self._quiet = True
        if self.popup.selected_text() is None:
            self.popup.hide()
        if self._thumb_job and self._thumb_job.isRunning():
            waiting = self.win.playlists.awaiting_art
            if not any(vid in waiting for vid, _, _ in self._thumb_job.items):
                self._thumb_job.requestInterruption()
        self.rows.clear()
        self.row_list, self.by_id, self.tracks = [], {}, []
        if not items:
            self.empty.set("No results", "Try different words.")
            self.stack.setCurrentWidget(self.empty)
            return
        pending = []
        for i, it in enumerate(items):
            vid = it["id"]
            track = StreamTrack(id=vid, title=it["title"], channel=it["channel"], duration=it["duration"])
            self.tracks.append(track)
            r = ResultRow(it, self.win.library, track)
            if self.compact:
                r.set_compact(True)
            r.play.connect(lambda i=i: self.play(i))
            r.download.connect(lambda t=track: self.win.choose_download([t], search=True))
            r.add_song.connect(lambda row=r: self.add_to_playlist(row))
            r.menu.connect(lambda pos, i=i: self.show_menu(i, pos))
            self.rows.add(r)
            self.row_list.append(r)
            self.by_id[vid] = i
            r.show_transfer(self.win.downloads.status.get(track.key))
            if vid in self._covers:
                self._covers.move_to_end(vid)
                r.set_thumb(self._covers[vid])
            else:
                saved = self.win.library.saved_path(track, cached_only=True)
                paths = [cover_path(track)]
                if saved:
                    paths.insert(0, cover_path(saved))
                urls = it.get("thumb") or ()
                if isinstance(urls, str):
                    urls = (urls,)
                pending.append((vid, paths, urls))
        self.stack.setCurrentWidget(self.rows)
        self.rows.verticalScrollBar().setValue(0)
        self.mark(self.win.engine.current)
        if pending:
            self._thumb_job = tw = ThumbWorker(pending)
            tw.got.connect(self.on_thumb)
            self.keep(tw)
            tw.start()

    def on_thumb(self, vid, data):
        # Artwork belongs to a video ID, never to a row number in an older search.
        self._covers[vid] = data
        self._covers.move_to_end(vid)
        while len(self._covers) > 72 or sum(map(len, self._covers.values())) > 12 * 1024 * 1024:
            self._covers.popitem(last=False)
        i = self.by_id.get(vid)
        if i is not None:
            self.row_list[i].set_thumb(data)
        current = self.win.engine.current
        if isinstance(current, StreamTrack) and current.id == vid:
            current.thumb = data
            self.win.refresh_stream_art(current)
        if vid in self.win.playlists.awaiting_art:
            self.win.playlists.awaiting_art.discard(vid)
            track = StreamTrack(id=vid)
            if save_preview(track, data):
                self.win.cover_ready(track)

    def add_to_playlist(self, row):
        self.popup.hide()
        menu = QMenu(self)
        menu.setMinimumWidth(188)
        self.win.fill_playlist_menu(menu, row.track)
        menu.aboutToHide.connect(menu.deleteLater)
        anchor = row.add_button
        at = anchor.mapToGlobal(QPoint(anchor.width(), anchor.height() + 4))
        menu.popup(at - QPoint(menu.sizeHint().width(), 0))

    def play(self, i):
        self.input.clearFocus()
        self.popup.hide()
        self.win.engine.play_queue(self.tracks, i)

    def mark(self, current):
        cid = getattr(current, "id", None)
        for r in self.row_list:
            r.set_playing(cid is not None and cid == r.item["id"])

    def show_menu(self, i, pos):
        m = QMenu(self)
        act(m, "Play", lambda: self.play(i))
        self.win.playlist_menu(m, self.tracks[i])
        m.exec(pos)
        m.deleteLater()

    def current_row(self, track):
        index = self.by_id.get(track.id)
        return self.row_list[index] if index is not None else None

    def update_downloads(self):
        for row in self.row_list:
            row.show_transfer(self.win.downloads.status.get(row.track.key))

    def download_failed(self, track, message):
        row = self.current_row(track)
        if row:
            row.fail(message)

    def done(self, source, path):
        track = source.track
        file = Path(path)
        self.win.library.note_download(track, file)
        if track.thumb or cover_path(track).is_file():
            try:
                save_preview(file, track.thumb or cover_path(track).read_bytes())
            except OSError:
                pass
        row = self.current_row(track)
        if row:
            row.finish(path)
        self.win.playlists.replace_with_local(track.key, file.name)
        if self.win.downloads.running:
            self.win.lib_timer.start()
        else:
            self.win.lib_timer.stop()
            self.win.library.refresh()


class CreditPage(QWidget):
    INSTAGRAM_URL = "https://www.instagram.com/reeaada/"

    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 8, 18, 8)
        layout.setSpacing(0)
        layout.addStretch(3)
        center = Qt.AlignmentFlag.AlignHCenter
        self.mark = Wordmark("full", 74)
        self.mark.setAccessibleName("Mzeka")
        layout.addWidget(self.mark, 0, center)
        layout.addSpacing(30)
        self.message = label(
            '<p style="line-height: 145%"><b>Music should be free.</b><br>'
            'Nobody should control what you hear or charge you to listen.<br>'
            'Fuck big institutions and big tech companies.</p>',
            "creditMessage", Qt.AlignmentFlag.AlignCenter, wrap=True)
        layout.addWidget(self.message)
        layout.addSpacing(24)
        self.byline = label("Made By 2R", "creditByline", Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.byline, 0, center)
        layout.addSpacing(4)
        self.instagram = pill("@reeaada", "creditInstagram", self.open_instagram, 32)
        self.instagram.setIcon(T.icon("instagram", T.ACCENT_TEXT, 17))
        self.instagram.setIconSize(QSize(17, 17))
        self.instagram.setAccessibleName("Open @reeaada on Instagram")
        self.instagram.setToolTip("Instagram · @reeaada")
        layout.addWidget(self.instagram, 0, center)
        layout.addStretch(4)

    def open_instagram(self):
        QDesktopServices.openUrl(QUrl(self.INSTAGRAM_URL))

    def set_tiny(self, tiny):
        self.mark.set_size(54 if tiny else 74)
        self.message.setStyleSheet("font-size: 14px;" if tiny else "")


# ---- Chrome: sidebar, mini player bar, expanded player, mini window --------------------------
class MiniPlayer(QWidget):
    """Widget-style mini player: the cover fills the card and glass controls float on top.
    Drag it to move, drag the corner to resize. The layout adapts to whatever size you pick."""

    def __init__(self, win):
        super().__init__()
        self.win = win
        e = win.engine
        self._raw, self._bg = None, None
        self.setWindowTitle(APP_NAME)
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint
                            | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setMinimumSize(190, 190)
        self.resize(360, 360)
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 22, 22, 20)
        root.setSpacing(0)
        top = QHBoxLayout()
        top.setSpacing(8)
        top.addStretch(1)
        self.pill = QFrame()
        self.pill.setObjectName("miniPill")
        self.pill.setFixedHeight(40)
        pl = QHBoxLayout(self.pill)
        pl.setContentsMargins(5, 5, 14, 5)
        pl.setSpacing(10)
        self.thumb = QLabel()
        self.thumb.setFixedSize(30, 30)
        texts = QVBoxLayout()
        texts.setSpacing(0)
        texts.addStretch(1)
        self.title = ElideLabel("Nothing playing", "miniTitle")
        self.sub = ElideLabel("", "miniSub")
        texts.addWidget(self.title)
        texts.addWidget(self.sub)
        texts.addStretch(1)
        pl.addWidget(self.thumb)
        pl.addLayout(texts, 1)
        top.addWidget(self.pill, 1000)
        self.pin = self._button("pin", "Always on top")
        self.pin.setCheckable(True)
        self.pin.setChecked(True)
        self.pin.toggled.connect(self._set_pinned)
        self.back = self._button("expand", "Back to the full app")
        self.back.clicked.connect(lambda: win.close_mini())
        self.close_btn = self._button("x", "Close")
        self.close_btn.clicked.connect(lambda: win.quit_app())
        for b in (self.pin, self.back, self.close_btn):
            top.addWidget(b, 0, Qt.AlignmentFlag.AlignTop)
        root.addLayout(top)
        root.addStretch(1)
        self.seek = MiniSeek(e)
        root.addWidget(self.seek)
        root.addSpacing(10)
        ctl = QHBoxLayout()
        ctl.addStretch(1)
        self.controls = ControlRow(e, glass=True)
        ctl.addWidget(self.controls)
        ctl.addStretch(1)
        root.addLayout(ctl)
        self.grip = QSizeGrip(self)
        self.grip.setFixedSize(16, 16)
        QShortcut(QKeySequence(Qt.Key.Key_Escape), self).activated.connect(win.close_mini)

    @staticmethod
    def _button(icon_name, tip):
        b = QToolButton()
        b.setObjectName("glassSmall")
        b.setFixedSize(40, 40)
        b.setIconSize(QSize(16, 16))
        b.setIcon(T.icon(icon_name, "#ffffff", 16))
        b.setToolTip(tip)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        return b

    def _set_pinned(self, on):
        self.pin.setIcon(T.icon("pin", T.ACCENT_TEXT if on else "#ffffff", 16))
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, on)
        self.show()

    def set_track(self, path, title, artist):
        if path is None:
            self._raw = QPixmap(str(T.ASSET_DIR / "vinyl.jpg"))
            self.thumb.setPixmap(T.app_icon().pixmap(30, 30))
            self.title.set_full_text("Nothing playing")
            self.sub.set_full_text("")
        else:
            self._raw = cover_raw(path)
            self.thumb.setPixmap(cover(path, 30, 15))
            self.title.set_full_text(title)
            self.sub.set_full_text(artist or path.suffix[1:].upper())
        self._rebuild_bg()
        self.update()

    # -- responsive: fewer elements as the card gets smaller
    def _apply_size(self):
        s = min(self.width(), self.height())
        self.pill.setVisible(s >= 240)
        self.sub.setVisible(s >= 300)
        self.pin.setVisible(s >= 300)
        self.seek.set_times_visible(s >= 260)
        self.controls.set_minimal(s < 215)

    def _inner(self):
        return QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5).adjusted(8, 8, -8, -8)

    def _rebuild_bg(self):
        if self._raw is None:
            self._bg = None
            return
        size = self._inner().size().toSize()
        if size.width() > 0 and size.height() > 0:
            self._bg = self._raw.scaled(size, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                        Qt.TransformationMode.SmoothTransformation)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._apply_size()
        self._rebuild_bg()
        self.grip.move(self.width() - 30, self.height() - 30)
        self.grip.raise_()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        outer = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#17181c"))                          # matte bezel
        p.drawRoundedRect(outer, 30, 30)
        inner = self._inner()
        clip = QPainterPath()
        clip.addRoundedRect(inner, 23, 23)
        p.setClipPath(clip)
        if self._bg is not None:
            p.drawPixmap(int(inner.left() + (inner.width() - self._bg.width()) / 2),
                         int(inner.top() + (inner.height() - self._bg.height()) / 2), self._bg)
        else:
            p.fillRect(inner, QColor(T.RAISED))
        shade = QLinearGradient(0, inner.top(), 0, inner.top() + 110)      # darkening so text stays readable
        shade.setColorAt(0, QColor(0, 0, 0, 110))
        shade.setColorAt(1, QColor(0, 0, 0, 0))
        p.fillRect(inner, shade)
        shade = QLinearGradient(0, inner.bottom() - 190, 0, inner.bottom())
        shade.setColorAt(0, QColor(0, 0, 0, 0))
        shade.setColorAt(1, QColor(0, 0, 0, 190))
        p.fillRect(inner, shade)
        p.setClipping(False)
        p.setPen(QPen(QColor(255, 255, 255, 30), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(outer, 30, 30)

    def mousePressEvent(self, e):                              # drag the window from anywhere on it
        if e.button() == Qt.MouseButton.LeftButton and self.windowHandle():
            self.windowHandle().startSystemMove()

    def closeEvent(self, e):
        e.accept()
        self.win.quit_app()


# ---- Main window -----------------------------------------------------------------------------
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        available = self.screen().availableGeometry()
        self.resize(min(1280, available.width()-32), min(840, available.height()-58))
        self.setMinimumSize(560, 540)
        self._quitting, self._last_error = False, None
        self._threads, self._anim, self._level, self._mini_placed = set(), None, None, False
        self.lyrics_cache, self.lyrics_pending = {}, set()
        self.lyric_key = self.lyric_data = None
        self.home_lyrics_open = self.queue_open = self.floating_queue = False
        self.lyric_lookup = QTimer(self)
        self.lyric_lookup.setSingleShot(True)
        self.lyric_lookup.setInterval(220)
        self.lyric_lookup.timeout.connect(self.request_lyrics)
        purge_stream_cache()
        self.library = Library()
        self.playlists = Playlists(self.library)
        self.recents = Recents()
        self.downloads = DownloadQueue(self.library)
        self.engine = Engine(self.library)

        self.root = Backdrop()
        self.setCentralWidget(self.root)
        self.root_lay = v = QVBoxLayout(self.root)
        v.setContentsMargins(14, 14, 14, 14)
        v.setSpacing(12)
        self.body = body = QHBoxLayout()
        body.setSpacing(12)
        self.sidebar = Sidebar(self)
        self.bar = PlayerPanel(self)
        self.bottom = BottomPlayer(self)
        self.bar.hide()
        self.stack = QStackedWidget()
        self.home, self.media = HomePage(self), AllMediaPage(self)
        self.lists, self.search = PlaylistsPage(self), SearchPage(self)
        self.credit = CreditPage()
        for page in (self.home, self.lists, self.media, self.search, self.credit):
            self.stack.addWidget(page)
        body.addWidget(self.sidebar)
        center = QVBoxLayout()
        center.setSpacing(14)
        header = QHBoxLayout()
        header.setSpacing(14)
        self.header_space = QWidget()
        header.addWidget(self.header_space, 1)
        self.header_search = search_field("Search All Medias")
        self.filter_timer=QTimer(self)
        self.filter_timer.setSingleShot(True)
        self.filter_timer.timeout.connect(lambda:self.media.filter(self.header_search.text()))
        self.header_search.textChanged.connect(self.filter_library)
        self.header_search.returnPressed.connect(self.submit_library_search)
        header.addWidget(self.header_search, 1)
        self.tools = Tools(self)
        self.download_panel = DownloadPanel(self)
        self.transfer_button = pill("", "profile", self.download_panel.show_details, 30)
        self.transfer_button.setAccessibleName("Show downloads")
        self.transfer_button.setIcon(T.icon("download", T.ACCENT_TEXT, 17))
        self.transfer_button.setFixedWidth(42)
        self.active_count=QLabel('',self.transfer_button)
        self.active_count.setFixedSize(16,16)
        self.active_count.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.active_count.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.active_count.setStyleSheet('background:#e60000;color:white;border-radius:8px;font-size:11px;font-weight:bold')
        self.active_count.move(25,0)
        self.active_count.hide()
        self.transfer_button.setToolTip('Downloads')
        self.tools.layout().insertWidget(0, self.transfer_button)
        header.addWidget(self.tools)
        center.addLayout(header)
        self.pages = QHBoxLayout()
        self.pages.setSpacing(14)
        self.pages.addWidget(self.stack, 1)
        self.pages.addWidget(self.bar)
        center.addLayout(self.pages, 1)
        body.addLayout(center, 1)
        v.addLayout(body, 1)
        v.addWidget(self.bottom)
        self.np = NowPlayingView(self, self.root)
        self.np.hide()
        self.mini = MiniPlayer(self)

        self.sidebar.selected.connect(self._tab)
        QApplication.instance().installEventFilter(self)
        QShortcut(QKeySequence("Ctrl+F"), self).activated.connect(self.find_in_page)
        self.folder_watch = QFileSystemWatcher(self)
        self.library.changed.connect(self.watch_music_folders)
        self.watch_music_folders()
        self.folder_watch.directoryChanged.connect(lambda _: self.lib_timer.start())
        QShortcut(QKeySequence("Ctrl+K"), self).activated.connect(self.focus_search)
        self.downloads.track_done.connect(self.search.done)
        self.downloads.track_failed.connect(self.search.download_failed)
        self.downloads.changed.connect(self.refresh_downloads)
        self.downloads.finished.connect(self._downloads_finished)
        self.lib_timer = QTimer(self)
        self.lib_timer.setSingleShot(True)
        self.lib_timer.setInterval(900)
        self.lib_timer.timeout.connect(self.library.refresh)
        self._cover_checked = {}
        self._index_worker=None
        self._new_art = set()
        self.library.changed.connect(self._backfill_covers)
        self.engine.track_changed.connect(self.on_track)
        self.engine.error.connect(self.on_audio_error)
        self.engine.art_ready.connect(self.refresh_stream_art)
        self.engine.resolved.connect(self.playlists.remember)
        self.engine.resolved.connect(self.recents.remember)
        QShortcut(QKeySequence(Qt.Key.Key_Escape), self).activated.connect(self.escape)
        QShortcut(QKeySequence("Ctrl+M"), self).activated.connect(self.open_mini)
        QShortcut(QKeySequence("Ctrl+M"), self.mini).activated.connect(self.close_mini)
        for window in (self, self.mini):
            for key, action in (("Ctrl+Space", self.toggle_playback),
                                ("Alt+Left", self.engine.prev),
                                ("Alt+Right", self.engine.next)):
                shortcut = QShortcut(QKeySequence(key), window)
                shortcut.setAutoRepeat(False)
                shortcut.activated.connect(action)
        self.cover_timer = QTimer(self)
        self.cover_timer.setSingleShot(True)
        self.cover_timer.setInterval(600)
        self.cover_timer.timeout.connect(self.refresh_covers)
        self.sidebar.select(TAB_HOME)
        self._backfill_covers()
        self.engine.queue_changed.connect(self.bar.refresh_queue)
        self.engine.queue_changed.connect(self.np.refresh_queue)
        self.library.changed.connect(lambda:F.analyze_library(self))
        self.engine.restore()
        QTimer.singleShot(500,lambda:F.analyze_library(self))

    def watch_music_folders(self):
        for path in (LIBRARY_DIR, FALLBACK_DIR):
            if str(path) not in self.folder_watch.directories() and path.is_dir():
                self.folder_watch.addPath(str(path))

    def toggle_playback(self):
        if self.engine.current is not None:
            self.engine.toggle()
        elif self.stack.currentWidget() is self.lists and self.lists.current is not None:
            self.lists.play()
        elif self.stack.currentWidget() is self.search and self.search.row_list:
            self.search.input.clearFocus()
            self.search.play(0)
        elif self.stack.currentWidget() is self.home and self.home.hero.tracks:
            self.home.hero.play_all()
        elif self.library.tracks:
            self.media.play(0)

    def find_in_page(self):
        if self.stack.currentWidget() is self.lists and self.lists.current is not None and not self.np.isVisible():
            self.lists.focus_filter()
        elif self.stack.currentIndex() in (TAB_HOME, TAB_MEDIA) and not self.np.isVisible():
            self.focus_library()
        else:
            self.focus_search()

    def escape(self):
        if self.np.isVisible():
            if self.np.panel_mode:
                self.np.close_panel()
            else:
                self.close_now_playing()
        elif self.search.popup.isVisible():
            self.search.popup.hide()
        elif self.lists.filter.isVisible():
            self.lists.close_filter()
        elif self.lists.isVisible() and self.lists.current is not None:
            self.lists.show_all()
        elif self.search.input.hasFocus():
            self.search.input.clearFocus()
        elif self.header_search.hasFocus() or self.header_search.text():
            self.header_search.clear()
            self.header_search.clearFocus()
        elif self.queue_open:
            self.close_queue()
        elif self.home_lyrics_open:
            self.close_home_lyrics()

    def eventFilter(self, obj, ev):
        if self.floating_queue and obj is self.stack and ev.type() in (QEvent.Type.Move, QEvent.Type.Resize):
            self.position_queue()
        if ev.type() != QEvent.Type.KeyPress or not isinstance(obj, QWidget):
            return False
        if obj.window() not in (self, self.mini) or QApplication.activeModalWidget() or QApplication.activePopupWidget():
            return False
        key = ev.key()
        media = (Qt.Key.Key_MediaPlay, Qt.Key.Key_MediaPause, Qt.Key.Key_MediaTogglePlayPause,
                 Qt.Key.Key_MediaNext, Qt.Key.Key_MediaPrevious)
        if key not in media:
            if ev.modifiers() != Qt.KeyboardModifier.NoModifier:
                return False
            if isinstance(obj, QLineEdit) or isinstance(QApplication.focusWidget(), QLineEdit):
                return False
        e = self.engine
        if key in (Qt.Key.Key_Space, *media):
            if not ev.isAutoRepeat():
                if key == Qt.Key.Key_MediaPrevious:
                    e.prev()
                elif key == Qt.Key.Key_MediaNext:
                    e.next()
                elif key == Qt.Key.Key_MediaPause:
                    if e.player.isPlaying():
                        e.toggle()
                elif key != Qt.Key.Key_MediaPlay or not e.player.isPlaying():
                    self.toggle_playback()
            return True
        if key in (Qt.Key.Key_Left, Qt.Key.Key_Right) and e.player.duration():
            delta = 5000 if key == Qt.Key.Key_Right else -5000
            e.seek(max(0, min(e.player.duration(), e.player.position() + delta)))
            return True
        if key in (Qt.Key.Key_Up, Qt.Key.Key_Down):
            e.set_volume(max(0, min(100, e.volume + (5 if key == Qt.Key.Key_Up else -5))))
            return True
        return False

    def focus_search(self):
        if self.np.isVisible():
            self.close_now_playing()
        self.sidebar.select(TAB_SEARCH)
        self.search.input.selectAll()

    def focus_library(self):
        self.sidebar.select(TAB_MEDIA)
        self.header_search.setFocus()
        self.header_search.selectAll()

    def filter_library(self, text):
        if text and self.stack.currentIndex() != TAB_MEDIA:
            self.sidebar.select(TAB_MEDIA)
            self.header_search.setFocus()
        self.filter_timer.stop()
        if text and len(self.library.tracks)>500:
            self.filter_timer.start(55)
        else:
            self.media.filter(text)

    def submit_library_search(self):
        if self.filter_timer.isActive():
            self.filter_timer.stop()
            self.media.filter(self.header_search.text())
        if not self.header_search.text().strip():
            self.focus_library()
        else:
            self.header_search.clearFocus()

    def _tab(self, i, detail=False):
        if i != TAB_HOME and self.home_lyrics_open:
            self.close_home_lyrics()
        if i != TAB_MEDIA:
            self.header_search.clear()
        self.stack.setCurrentIndex(i)
        plain = i in (TAB_PLAYLISTS, TAB_SEARCH)
        self.header_search.setVisible(not plain)
        self.header_space.setVisible(plain)
        self.tools.setObjectName("versionPanel" if plain else "tools")
        self.tools.style().unpolish(self.tools)
        self.tools.style().polish(self.tools)
        if i == TAB_PLAYLISTS:
            if detail:
                self.lists.reload()
            else:
                self.lists.show_all()
        self._relayout()
        if i == TAB_SEARCH:
            self.search.input.setFocus()
        else:
            self.search.popup.hide()
            self.search.live_timer.stop()
            self.search.suggest_timer.stop()
            self.search.input.clearFocus()
            self.search.input.clear()

    def keep(self, worker):
        self._threads.add(worker)
        worker.finished.connect(lambda: self._threads.discard(worker))

    def toggle_queue(self):
        if self.queue_open:
            self.close_queue()
        elif self.engine.current is not None:
            self.queue_open = True
            self.bottom.style_queue(True)
            self._relayout()
            self.bar.refresh_queue()

    def close_queue(self):
        self.queue_open = False
        self.bottom.style_queue(False)
        self._relayout()

    def position_queue(self):
        # Overlay the right edge on small windows so the underlying page still fits.
        anchor = self.stack.mapTo(self.root, QPoint(self.stack.width() - self.bar.width(), 0))
        self.bar.setGeometry(anchor.x(), anchor.y(), self.bar.width(), self.stack.height())

    # -- responsive layout
    def _relayout(self):
        w, h = self.width(), self.height()
        compact = w < 900
        docked = self.queue_open and w >= 1030
        floating = self.queue_open and not docked
        gap = 12 if compact else 19
        page_width = w - (62 if compact else 202) - gap*2 - 14 - (250 if docked else 0)
        narrow = page_width < 680
        density = (0 if page_width < 540 or h < 610 else 1 if h < 740 or page_width < 660
                   else 2 if page_width < 920 or h < 800 else 3)
        level = (compact, docked, floating, narrow, page_width < 890, h < 710, density, w < 760)
        if level == self._level:
            return
        self._level = level
        self.root_lay.setContentsMargins(0, 0, 0, 0)
        self.body.setContentsMargins(gap, gap, gap, 0)
        self.body.setSpacing(14)
        self.sidebar.set_compact(compact)
        if floating != self.floating_queue:
            self.floating_queue = floating
            if floating:
                self.pages.removeWidget(self.bar)
            else:
                self.pages.addWidget(self.bar)
        self.bar.setVisible(self.queue_open)
        if floating:
            self.position_queue()
            self.bar.raise_()
            if self.np.isVisible():
                self.np.raise_()
        self.bar.set_density(h < 710)
        self.bottom.set_compact(w < 760)
        self.home.hero.set_density(density)
        self.media.set_compact(narrow)
        self.lists.set_layout(page_width < 890, narrow)
        self.credit.set_tiny(narrow)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._relayout()
        if self.np.isVisible():
            self.np.setGeometry(self.root.rect())

    # Batch artwork notifications and touch only the affected rows.
    def _backfill_covers(self):
        if self._quitting:
            return
        versions=self.library._versions
        pending=[p for p in self.library.tracks if self._cover_checked.get(p)!=versions[p]]
        if not pending:
            return
        if self._index_worker:
            # Serialize cache writes across bursts of downloads.
            return
        self._cover_checked=versions
        worker=self._index_worker=CoverWorker(self.library,pending)
        worker.got.connect(self.cover_ready)
        worker.indexed.connect(self.library.accept_index)
        worker.ready.connect(self._indexed)
        worker.finished.connect(self._index_finished)
        self.keep(worker)
        worker.start()

    def _index_finished(self):
        self._index_worker=None
        self._backfill_covers()
        if self.search.isVisible():
            self.search.prepare()

    def _indexed(self):
        if self._quitting:
            return
        if self.media.query or self.library.catalog.get('sort_media') in ('title','reverse','artist','short','long'):
            self.media.filter(self.media.query,reset_scroll=False)
        if self.lists.isVisible():
            self.lists.reload()
        if self.search.isVisible():
            self.search.prepared({},{})

    def cover_ready(self, path):
        self._new_art.add(path)
        if not self.cover_timer.isActive():
            self.cover_timer.start()

    def refresh_covers(self):
        changed, self._new_art = self._new_art, set()
        if not changed:
            return
        for page in (self.media, self.lists):
            for row in page.rows.live.values():
                if row.path in changed:
                    row.refresh_art()
        for row in (*self.home.lines, *self.bar.list.live.values(), *self.np.queue.live.values()):
            if row.track in changed:
                row.art.setPixmap(cover(row.track, row.art.width(), 6))
        if self.playlists.data:
            self.home.refresh_playlists()
            self.sidebar.refresh()
            if self.lists.current is not None:
                self.lists.update_cover()
            else:
                self.lists.fill_grid()
        current = self.engine.current
        if current in changed:
            self.refresh_stream_art(current)

    def refresh_downloads(self):
        q = self.downloads
        analyzer=getattr(self,'analyzer',None)
        if analyzer:
            analyzer.busy.set() if q.running else analyzer.busy.clear()
        btn = self.transfer_button
        self.active_count.setVisible(bool(q.active))
        self.active_count.setText(str(len(q.active)))
        btn.setToolTip('Downloads\n'+q.summary())
        if self.download_panel.isVisible():
            self.download_panel.refresh()

    def _downloads_finished(self, ok, bad):
        if self.lib_timer.isActive():
            self.lib_timer.stop()
            self.library.refresh()
        self.refresh_downloads()

    def open_playlist(self, name):
        self.lists.current = name
        if self.stack.currentWidget() is not self.lists:
            self.sidebar.set_page(TAB_PLAYLISTS)
            self._tab(TAB_PLAYLISTS, detail=True)
        else:
            self.lists.reload()

    def on_track(self, path, record=True):
        self.home.mark(path)
        self.media.mark(path)
        self.lists.mark(path)
        self.search.mark(path)
        if path is None:
            self.close_queue()
            self.start_lyrics_check(None)
            self.bottom.clear_track()
            if self.mini.isVisible():
                self.mini.set_track(None, "", "")
            self.bar.track = self.np.path = None
            self.np.hide()
            return
        if record and not self.engine.restoring and self.engine._want_play:
            catalog.record(self.library,path)
            self.recents.track_played(path)
        title, artist = self.library.names(path)
        self.bar.set_track(path, title, artist)
        self.bottom.set_track(path, title, artist)
        self.bottom.style_queue(self.queue_open)
        self._relayout()
        if self.mini.isVisible():
            self.mini.set_track(path, title, artist)
        self.np.update_track(path)
        if track_key(path) != self.lyric_key:
            self.start_lyrics_check(path)
        if self.np.isVisible():
            self.np.refresh_queue()

    def refresh_stream_art(self, track):
        if self.engine.current == track:
            self.np.update_track(track)
            self.bottom.art.setPixmap(cover(track, 54, 8))
            self.bar.paint_cover()
            if self.mini.isVisible():
                self.mini.set_track(track, *self.library.names(track))

    # One debounced lookup supplies both players. Never display results for a previous track.
    def start_lyrics_check(self, path):
        self.lyric_lookup.stop()
        self.lyric_key = track_key(path) if path is not None else None
        self.lyric_data = None
        self.np.reset_lyrics()
        self.home.hide_lyrics()
        self.bottom.style_lyrics(False, False, "Checking for lyrics…")
        if path is None:
            self.home_lyrics_open = False
            self.bottom.style_lyrics(False, False, "Play a song to check for lyrics")
        elif self.lyric_key in self.lyrics_cache:
            self._lyrics_ready(self.lyric_key, self.lyrics_cache[self.lyric_key])
        elif self.lyric_key not in self.lyrics_pending:
            self.lyric_lookup.start()

    def request_lyrics(self):
        path = self.engine.current
        key = self.lyric_key
        if path is None or track_key(path) != key or key in self.lyrics_pending:
            return
        self.lyrics_pending.add(key)
        title, artist = self.library.names(path)
        w = LyricsWorker(key, title, artist, self.library.duration(path), self.library.saved_path(path,cached_only=True))
        w.ready.connect(self._lyrics_ready)
        self.keep(w)
        w.start()

    def _lyrics_ready(self, key, data):
        self.lyrics_pending.discard(key)
        valid = usable_lyrics(data)
        if valid:
            self.lyrics_cache[key] = data
            if len(self.lyrics_cache) > 64:
                self.lyrics_cache.pop(next(iter(self.lyrics_cache)))
        if key != self.lyric_key or self.engine.current is None or track_key(self.engine.current) != key:
            return
        self.lyric_data = data if valid else None
        self.np.set_lyrics_available(self.lyric_data)
        if self.home_lyrics_open and valid:
            self.home.show_lyrics(data)
        elif not valid:
            self.home_lyrics_open = False
            self.home.hide_lyrics()
        self.update_lyrics_button()

    def update_lyrics_button(self):
        enabled = self.lyric_data is not None
        tip = "Hide lyrics" if self.home_lyrics_open else "Show lyrics"
        self.bottom.style_lyrics(enabled, enabled and self.home_lyrics_open,
                                 tip if enabled else "Lyrics unavailable")

    def toggle_home_lyrics(self):
        if self.home_lyrics_open:
            self.close_home_lyrics()
        elif self.lyric_data is not None:
            if self.floating_queue:
                self.close_queue()
            if self.stack.currentIndex() != TAB_HOME:
                self.sidebar.select(TAB_HOME)
            self.home_lyrics_open = True
            self.home.show_lyrics(self.lyric_data)
            self.update_lyrics_button()

    def close_home_lyrics(self):
        self.home_lyrics_open = False
        self.home.hide_lyrics()
        self.update_lyrics_button()

    def sync_lyrics(self):
        player = self.engine.player
        for view in (self.home.lyrics_page.lyrics, self.np.lyrics):
            if view.isVisible():
                view.on_position(player.position(), player.duration())

    # -- expanded player (slides up from the bottom)
    def open_now_playing(self):
        if self.engine.current is None:
            return
        self.search.popup.hide()
        self.header_search.clearFocus()
        self.search.input.clearFocus()
        self.lists.filter.clearFocus()
        self.np.close_panel()
        if self.lyric_data is None and not self.lyric_lookup.isActive() and self.lyric_key not in self.lyrics_pending:
            self.start_lyrics_check(self.engine.current)
        self.np.update_track(self.engine.current)
        w, h = self.root.width(), self.root.height()
        self.np.setGeometry(0, h, w, h)
        self.np.show()
        self.np.raise_()
        self._slide(QPoint(0, h), QPoint(0, 0))

    def close_now_playing(self):
        if not self.np.isVisible():
            return
        h = self.root.height()
        self._slide(QPoint(0, 0), QPoint(0, h), then=self.np.hide)

    def _slide(self, start, end, then=None):
        if self._anim:
            self._anim.stop()
            self._anim.deleteLater()
        self._anim = QPropertyAnimation(self.np, b"pos", self)
        self._anim.setDuration(320)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.setStartValue(start)
        self._anim.setEndValue(end)
        if then:
            self._anim.finished.connect(then)
        self._anim.start()

    # -- mini player window
    def open_mini(self):
        cur = self.engine.current
        if cur is None:
            self.mini.set_track(None, "", "")
        else:
            title, artist = self.library.names(cur)
            self.mini.set_track(cur, title, artist)
        self.search.popup.hide()
        self.header_search.clearFocus()
        self.search.input.clearFocus()
        self.np.hide()
        if not self._mini_placed:                       # first time: bottom-right corner of the screen
            self._mini_placed = True
            area = self.screen().availableGeometry()
            self.mini.move(area.right() - self.mini.width() - 24, area.bottom() - self.mini.height() - 24)
        self.hide()
        self.mini.show()
        self.mini.raise_()

    def close_mini(self):
        self.mini.hide()
        self._show()

    # -- audio problems are shown instead of failing silently
    def on_audio_error(self, msg):
        self.bottom.status(msg)
        if msg != self._last_error:
            self._last_error = msg
            if isinstance(self.engine.current, StreamTrack):
                hint = "Check your internet connection, or try another song."
            else:
                hint = "Tip: pick another output with the speaker button in the bottom bar."
            short = msg if len(msg) < 160 else msg[:157] + "…"
            QTimer.singleShot(0, lambda: T.notify(self, "Couldn’t play this song", f"{short}\n\n{hint}"))

    # -- shared actions used by several pages
    def choose_download(self, tracks, search=False):
        if not tracks:
            return
        busy = self.downloads.pending_keys()
        available=[t for t in tracks if t.key not in busy and not self.library.saved_path(t,cached_only=True)]
        wav_only = False
        if not available and search and len(tracks)==1 and tracks[0].key not in busy:
            if not self.library.skip_download(tracks[0], 'wav', search=True):
                available = tracks
                wav_only = True
        if not available:
            T.notify(self,'Downloads','These tracks are already saved or queued.')
            return
        dialog = FormatPicker(self, available, wav_only=wav_only)

        def start():
            self.downloads.add(available, dialog.kind, search=search)

        dialog.accepted.connect(start)
        dialog.open()

    def playlist_menu(self, menu, track):
        act(menu,'Play next',lambda:self.engine.enqueue(track,True))
        act(menu,'Add to queue',lambda:self.engine.enqueue(track))
        menu.addSeparator()
        self.fill_playlist_menu(menu.addMenu("Add to Playlist"), track)

    def fill_playlist_menu(self, sub, track):
        for name in self.playlists.data:
            item = act(sub, name.replace("&","&&"), lambda n=name: self.playlists.add(n, track))
            if self.playlists.contains(name, track):
                item.setCheckable(True)
                item.setChecked(True)
                item.setEnabled(False)
        if self.playlists.data:
            sub.addSeparator()
        create = act(sub, "New Playlist…", lambda: self.new_playlist(add=track))
        create.setIcon(T.icon("plus", T.MUTED_BRIGHT, 16))

    def new_playlist(self, add=None):
        name = T.ask_text(self, "New Playlist", "Give your playlist a name.", "", ok="Create")
        if not name:
            return
        if name in self.playlists.data:
            T.notify(self, "Name already used", "Pick a different name.")
            return
        self.playlists.create(name)
        if add:
            self.playlists.add(name, add)
        elif self.stack.currentWidget() is self.lists:
            self.open_playlist(name)

    def delete_track(self, path):
        if path.parent not in (LIBRARY_DIR,FALLBACK_DIR):
            if not T.confirm(self,'Remove from Library?',f'“{path.stem}” will stay on your computer.'):
                return
        elif not T.confirm(self,'Delete Song?',f'“{path.stem}” will be deleted from your computer.'):
            return
        state=self.engine.release_song(path)
        try:
            self.library.delete(path)
            self.engine.prune_queue({path})
        except OSError as exc:
            if state:
                self.engine.restore_song(state)
            T.notify(self, "Couldn’t delete the file", str(exc))

    # -- closing the window quits the whole app (no background process is left behind)
    def _show(self):
        self.mini.hide()
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def quit_app(self):
        if self._quitting:
            return
        self._quitting = True
        for worker in self._threads:
            worker.requestInterruption()
        for key in list(self.downloads.active):
            self.downloads.cancel(key)
        self.engine.shutdown()
        self.mini.hide()
        self.hide()
        QApplication.quit()

    def closeEvent(self, event):
        event.accept()
        self.quit_app()

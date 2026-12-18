"""Library actions, playback preferences and the transfer monitor."""
from PySide6.QtCore import Qt, QSize, QTimer
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QWidget, QCheckBox, QComboBox,
                               QSlider, QToolButton, QFileDialog, QScrollArea, QProgressBar)
from . import theme as T, audio, catalog
from .widgets import act, label, pill, ElideLabel


class Heart(QToolButton):
    def __init__(self,lib,track=None,engine=None):
        super().__init__()
        self.playlists=lib.playlists
        self.track=track
        self.engine=engine
        self.setFixedSize(30,30)
        self.setIconSize(QSize(18,18))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setObjectName('songTool')
        self.clicked.connect(self.toggle_like)
        self.playlists.changed.connect(self.sync)
        if engine:
            engine.track_changed.connect(self.sync)
        self.sync()

    def toggle_like(self):
        if self.track:
            self.playlists.like(self.track)

    def sync(self):
        if self.engine:
            self.track=self.engine.current
        liked=self.track and self.playlists.contains(catalog.LIKED,self.track)
        self.setEnabled(bool(self.track))
        self.setIcon(T.icon('liked' if liked else 'heart',T.ACCENT_TEXT if liked else T.MUTED_BRIGHT,18))
        self.setToolTip('Remove from Liked Songs' if liked else 'Add to Liked Songs')
        self.setAccessibleName(self.toolTip())


def sort_menu(menu,current,callback,manual=False):
    for key,title in ([('manual','Manual')] if manual else [])+catalog.SORTS:
        a=act(menu,title,lambda k=key:callback(k))
        a.setCheckable(True)
        a.setChecked(key==current)


class Dialog(QDialog):
    def __init__(self,win,title):
        super().__init__(win)
        self.setWindowTitle(title)
        self.setStyleSheet('QDialog {background:#151515;} QCheckBox,QComboBox {color:#f3f3f3; padding:5px;} '
                           'QComboBox,QComboBox QAbstractItemView {background:#272727;color:white;} '
                           'QSlider::groove:vertical {width:4px;background:#444;border-radius:2px;} '
                           'QSlider::handle:vertical {background:#ff2424;height:13px;margin:0 -5px;border-radius:6px;}')
        self.body=QVBoxLayout(self)
        self.body.setContentsMargins(22,18,22,18)
        self.body.setSpacing(14)
        self.body.addWidget(label(title,'trackTitle'))

    def row(self):
        row=QHBoxLayout()
        self.body.addLayout(row)
        return row

    def buttons(self,title):
        row=self.row()
        row.addStretch()
        row.addWidget(pill('Cancel','ghost',self.reject))
        row.addWidget(pill(title,'primary',self.accept))


class SoundControls(QWidget):
    """Shared live controls for the main settings dialog and expanded player."""
    def __init__(self,win):
        super().__init__()
        self.engine=win.engine
        self.loading=True
        self.setObjectName('soundControls')
        self.setStyleSheet("""
            QCheckBox { color:#eee; spacing:8px; padding:4px 0; font-size:13px; }
            QCheckBox::indicator { width:16px; height:16px; border-radius:5px;
                background:#292929; border:1px solid #777; }
            QCheckBox::indicator:checked { background:#ff1c22; border:1px solid #ff1c22; }
            QComboBox { color:white; background:#2b2b2b; border-radius:8px; padding:7px 12px;
                min-width:104px; font-size:13px; }
            QComboBox QAbstractItemView { background:#242424; color:white; selection-background-color:#ce1116; }
            QSlider::groove:vertical {width:4px;background:#464646;border-radius:2px;}
            QSlider::add-page:vertical {background:#fa1a21;border-radius:2px;}
            QSlider::handle:vertical {background:white;height:13px;margin:0 -5px;border-radius:6px;}
            QSlider::handle:vertical:hover {background:#ff3438;}
            QLabel#dbValue {font-size:11px;color:#ddd;}
            QLabel#bandTitle {font-size:11px;color:#aaa;}
        """)
        self.body=QVBoxLayout(self)
        self.body.setContentsMargins(0,4,0,6)
        self.body.setSpacing(14)
        header=self.row()
        self.enabled=QCheckBox('Enable EQ')
        header.addWidget(self.enabled)
        header.addStretch()
        self.preset=QComboBox()
        self.preset.setAccessibleName('Equalizer preset')
        self.preset.addItems([*audio.PRESETS,'Custom'])
        header.addWidget(self.preset)
        self.sliders=[]
        row=self.row(1)
        row.setSpacing(0)
        center=Qt.AlignmentFlag.AlignCenter
        for i,name in enumerate(['Pre',*[str(f) if f<1000 else f'{f//1000}k' for f in audio.BANDS]]):
            column=QVBoxLayout()
            column.setSpacing(7)
            row.addLayout(column,1)
            value=label('0','dbValue',center)
            column.addWidget(value)
            slider=QSlider(Qt.Orientation.Vertical)
            slider.setRange(-12,12)
            slider.setMinimumHeight(120)
            slider.setFixedWidth(26)
            slider.setAccessibleName('Preamp' if not i else f'{audio.BANDS[i-1]} Hz')
            self.sliders.append(slider)
            column.addWidget(slider,1,Qt.AlignmentFlag.AlignHCenter)
            column.addWidget(label(name,'bandTitle',center))
            slider.valueChanged.connect(lambda v,l=value,s=slider:self.set_db(l,s,v))
            slider.setToolTip(slider.accessibleName()+' · 0 dB')
        info=self.row()
        info.addWidget(label('Gain in dB   ·   Frequency in Hz','fine'))
        info.addStretch()
        info.addWidget(pill('Reset','secondary',lambda:self.select('Flat'),30))
        self.normalize=QCheckBox('Normalize volume to −14 LUFS')
        self.body.addWidget(self.normalize)
        row=self.row()
        row.addWidget(label('Crossfade','trackTitle'))
        self.fade=QSlider(Qt.Orientation.Horizontal)
        self.fade.setRange(0,12)
        row.addWidget(self.fade,1)
        self.seconds=label('','trackMeta')
        self.seconds.setFixedWidth(42)
        row.addWidget(self.seconds)
        self.preset.currentTextChanged.connect(self.select)
        for signal in (self.enabled.toggled,self.normalize.toggled,self.fade.valueChanged):
            signal.connect(self.preview)
        self.sync()

    def row(self,stretch=0):
        row=QHBoxLayout()
        self.body.addLayout(row,stretch)
        return row

    def sync(self):
        cfg=self.engine.cfg
        self.loading=True
        self.normalize.setChecked(cfg['normalize'])
        self.enabled.setChecked(cfg['enabled'])
        self.preset.setCurrentText(cfg['preset'])
        for slider,value in zip(self.sliders,[cfg['preamp'],*cfg['bands']]):
            slider.setValue(value)
        self.fade.setValue(cfg['crossfade'])
        self.time_label()
        self.loading=False

    def time_label(self):
        t=self.fade.value()
        self.seconds.setText(f'{t} s' if t else 'Off')

    def preview(self):
        if not self.loading:
            self.time_label()
            self.engine.configure(self.values(),persist=False)

    def set_db(self,display,slider,value):
        display.setText(f'{value:+}' if value else '0')
        slider.setToolTip(f'{slider.accessibleName()} · {value:+} dB')
        if not self.loading:
            self.loading=True
            self.preset.setCurrentText('Custom')
            self.enabled.setChecked(True)
            self.loading=False
            self.preview()

    def select(self,name):
        if self.loading:
            return
        self.loading=True
        self.preset.setCurrentText(name)
        if name in audio.PRESETS:
            for slider,value in zip(self.sliders,[0]+audio.PRESETS[name]):
                slider.setValue(value)
        self.enabled.setChecked(True)
        self.loading=False
        self.preview()

    def values(self):
        return dict(normalize=self.normalize.isChecked(),enabled=self.enabled.isChecked(),
                    preset=self.preset.currentText(),preamp=self.sliders[0].value(),
                    bands=[s.value() for s in self.sliders[1:]],crossfade=self.fade.value())


class Sound(Dialog):
    def __init__(self,win):
        super().__init__(win,'Audio settings')
        self.resize(590,475)
        before=win.engine.cfg
        self.controls=SoundControls(win)
        self.body.addWidget(self.controls,1)
        self.buttons('Done')
        self.accepted.connect(lambda:win.engine.configure(self.controls.values()))
        self.rejected.connect(lambda:win.engine.configure(before))


def sound(win):
    dialog=Sound(win)
    dialog.exec()
    dialog.deleteLater()


def scan(page,rescan=False):
    win=page.win
    lib=win.library
    roots=dict(lib.catalog.get('roots',{}))
    if not rescan:
        directory=QFileDialog.getExistingDirectory(win,'Choose a music folder')
        if not directory:
            return
        dialog=Dialog(win,'Add from folder')
        dialog.resize(460,245)
        dialog.body.addWidget(label(directory,'trackMeta',wrap=True))
        copy=QCheckBox('Copy into my Mzeka music folder')
        update=QCheckBox('Write cleaned tags and artwork to original files')
        update.setChecked(True)
        def toggle(on):
            update.setEnabled(not on)
            update.setText('Tags will be written to copies only' if on else
                           'Write cleaned tags and artwork to original files')
        copy.toggled.connect(toggle)
        dialog.body.addWidget(copy)
        dialog.body.addWidget(update)
        dialog.body.addWidget(label('Includes subfolders. Rescan uses the same choices.','fine'))
        dialog.buttons('Add music')
        accepted=dialog.exec()
        dialog.deleteLater()
        if not accepted:
            return
        roots[directory]=dict(copy=copy.isChecked(),update=copy.isChecked() or update.isChecked())
        from pathlib import Path
        lib.catalog['excluded']=[name for name in lib.catalog.get('excluded',[])
                                 if not Path(name).is_relative_to(directory)]
    if not roots:
        return T.notify(win,'No folders yet','Choose Add from folder first.')
    page.import_btn.setEnabled(False)
    page.rescan.setEnabled(False)
    worker=catalog.Scan(lib,roots)
    def complete(kept,errors):
        page.import_btn.setEnabled(True)
        page.rescan.setEnabled(True)
        page.rescan.setText('Rescan')
        lib.catalog.update(roots=roots,imports=kept)
        lib.persist()
        lib.refresh()
        if errors:
            T.notify(win,'Folder scan',f'{len(kept)} indexed. {len(errors)} unavailable.\n'+'\n'.join(errors[:3]))
    worker.result.connect(complete)
    worker.progress.connect(page.rescan.setText)
    win.keep(worker)
    worker.start()


def analyze_library(win):
    if getattr(win,'analyzing',False):
        win.scan_again=True
        return
    lib=win.library
    gains=lib.catalog.setdefault('gain',{})
    todo=[]
    for path,(mtime,size) in lib._versions.items():
        if gains.get(str(path),[None])[0]!=[size,mtime]:
            todo.append(path)
    if not todo or win._quitting:
        return
    win.analyzing=True
    win.scan_again=False
    worker=catalog.Analyzer(todo)
    win.analyzer=worker
    if win.downloads.running:
        worker.busy.set()
    def store(path,version,gain):
        if lib._versions.get(path)!=(version[1],version[0]):
            return
        gains[str(path)]=[version,gain]
        lib.save_later()
        if win.engine.cfg['normalize'] and win.engine.current==path:
            win.engine.configure(win.engine.cfg,persist=False)
    def done():
        win.analyzing=False
        win.analyzer=None
        if win.scan_again:
            QTimer.singleShot(0,lambda:analyze_library(win))
    win.keep(worker)
    worker.found.connect(store)
    worker.finished.connect(done)
    worker.start()


class DownloadPanel(Dialog):
    def __init__(self,win):
        super().__init__(win,'Downloads')
        self.resize(580,440)
        self.q=win.downloads
        self.summary=label('','trackMeta')
        self.body.addWidget(self.summary)
        scroll=QScrollArea()
        scroll.setWidgetResizable(True)
        inside=QWidget()
        self.rows=QVBoxLayout(inside)
        self.rows.setContentsMargins(0,0,8,0)
        self.rows.setSpacing(14)
        self.rows.addStretch()
        scroll.setWidget(inside)
        self.body.addWidget(scroll,1)
        self.buttons_by_key={}
        self.last_state={}
        bottom=self.row()
        bottom.addStretch()
        bottom.addWidget(pill('Close','secondary',self.hide))

    def show_details(self):
        self.refresh()
        self.show()
        self.raise_()
        self.activateWindow()

    def action(self,key):
        if key in self.q.status:
            self.q.cancel(key)
        else:
            self.q.retry(key)

    def refresh(self):
        self.summary.setText(self.q.summary() if self.q.jobs else 'No downloads yet')
        for key,job in self.q.jobs.items():
            if key not in self.buttons_by_key:
                row=QHBoxLayout()
                text=QVBoxLayout()
                text.addWidget(ElideLabel(job['track'].title,'trackTitle'))
                detail=ElideLabel('','trackMeta')
                text.addWidget(detail)
                progress=QProgressBar()
                progress.setFixedHeight(4)
                progress.setTextVisible(False)
                text.addWidget(progress)
                action=pill('Cancel','secondary',lambda checked=False,k=key:self.action(k),32)
                action.setMinimumWidth(78)
                row.addLayout(text,1)
                row.addWidget(action)
                self.rows.insertLayout(self.rows.count()-1,row)
                self.buttons_by_key[key]=detail,progress,action
            detail,progress,action=self.buttons_by_key[key]
            state=job['state']
            status=self.q.status.get(key)
            if not status and self.last_state.get(key)==state:
                continue
            self.last_state[key]=state
            line=status.line() if status else job['kind'].upper()+' · '+(job['error'] or state)
            if state not in line:
                line=state+' · '+line
            detail.set_full_text(line)
            detail.setToolTip(line)
            progress.setValue((status.percent or 0) if status else (100 if state=='Done' else 0))
            action.setVisible(state!='Done')
            action.setEnabled(state!='Cancelling')
            action.setText('Cancel' if status else 'Retry')

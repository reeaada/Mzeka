import os,sys,wave,tempfile
from pathlib import Path
def offline(event,args):
    if event in ('socket.getaddrinfo','socket.connect','socket.sendto'):
        raise RuntimeError('Offline test')
sys.addaudithook(offline)
folder=Path(sys.argv[1]).resolve()/'usr/share/mzeka-desktop'
sys.path.insert(0,str(folder))
with tempfile.TemporaryDirectory() as temp:
    os.environ.update(HOME=temp, USERPROFILE=temp, LOCALAPPDATA=temp, XDG_CACHE_HOME=temp, APPDATA=temp,QT_QPA_PLATFORM='offscreen',QT_MEDIA_BACKEND='ffmpeg')
    import launch
    launch.paths()
    from app import core,window,theme
    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import QTimer,QUrl,QEventLoop
    from PySide6.QtMultimedia import QMediaPlayer
    import yt_dlp,yt_dlp_ejs,websockets,requests
    for lib in [yt_dlp,yt_dlp_ejs,websockets,requests]:
        assert Path(lib.__file__).is_relative_to(folder),lib
    with yt_dlp.YoutubeDL({'quiet':True,'noprogress':True}) as engine:
        assert engine.get_info_extractor('Youtube')
    assert core.APP_VERSION=='v0.0.23' and core.DATA_DIR.parent==Path(temp)
    print('Verified packaged player modules and online extractor offline.')
    core.LIBRARY_DIR.mkdir(exist_ok=True,parents=True)
    track=core.LIBRARY_DIR/'Artist - Test.wav'
    with wave.open(str(track),'wb') as out:
        out.setparams((1,2,16000,0,'NONE',''))
        out.writeframes(b'\x00\x00'*48000)
    core.fetch_cover=lambda *a:False
    core.fetch_lyrics=lambda *a:{}
    app=QApplication([])
    theme.apply(app)
    assert not theme.app_icon().isNull()
    win=window.MainWindow()
    win.show()
    def pump(ms):
        loop=QEventLoop()
        QTimer.singleShot(ms,loop.quit)
        loop.exec()
    pump(240)
    assert win.tools.version.text()=='v0.0.23'
    assert win.library.tracks==[track]
    for page in [1,2,3,0]:
        win.sidebar.buttons[page].click()
        pump(70)
        assert win.stack.currentIndex()==page
    p=QMediaPlayer()
    assert p.isAvailable()
    p.setSource(QUrl.fromLocalFile(str(track)))
    for i in range(35):
        pump(90)
        if p.duration()>0:break
    assert p.duration()==3000
    p.setSource(QUrl())
    # Match the application shutdown path and drain asynchronous callbacks.
    win._quitting=True
    win.lib_timer.stop()
    win.hide()
    for w in list(win._threads):
        w.requestInterruption()
        assert w.wait(15000)
    pump(90)
    win.engine.shutdown()
    p.deleteLater()
    win.engine.deleteLater()
    win.deleteLater()
    pump(150)
    print('Passed app v0.0.23, 4 tabs, offline library, audio decoder and artwork.')
    app.shutdown()

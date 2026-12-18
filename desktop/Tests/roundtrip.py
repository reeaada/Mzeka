import os,sys,wave,tempfile
from pathlib import Path
def offline(event,args):
    if event in ('socket.getaddrinfo','socket.connect','socket.sendto'):
        raise RuntimeError('Offline test')
sys.addaudithook(offline)
folder=Path(__file__).resolve().parents[1]/'Source'
sys.path.insert(0,str(folder))
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
    os.environ.update(HOME=temp, USERPROFILE=temp, LOCALAPPDATA=temp, XDG_CACHE_HOME=temp, APPDATA=temp,QT_QPA_PLATFORM='offscreen',QT_MEDIA_BACKEND='ffmpeg')
    from app import core,window,theme
    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import QTimer,QUrl,QEventLoop
    from PySide6.QtMultimedia import QMediaPlayer
    assert core.APP_VERSION=='v0.0.23' and core.DATA_DIR.parent==Path(temp)
    import shutil,subprocess,traceback,math
    from unittest.mock import patch
    from app import metadata,features,catalog,audio
    import mutagen,yt_dlp
    from PySide6.QtCore import QThread
    from PySide6.QtGui import QImage
    app=QApplication([])
    theme.apply(app)
    errors=[]
    def hook(*args):
        traceback.print_exception(*args)
        errors.append(args)
    sys.excepthook=hook
    def pump(ms):
        loop=QEventLoop()
        QTimer.singleShot(ms,loop.quit)
        loop.exec()
    def wait_for(check):
        for _ in range(150):
            if check():
                return
            pump(30)
        raise AssertionError('Timed out waiting for worker')
    def scan(lib,roots):
        job=catalog.Scan(lib,roots)
        found=[]
        job.result.connect(lambda kept,errors:found.extend([kept,errors]))
        job.run()
        kept,fail=found
        assert not fail,fail
        lib.catalog.update(imports=kept,roots=roots)
        lib.persist()
        lib.refresh()
        return list(lib.tracks)
    core.fetch_cover=lambda *a:False
    core.fetch_lyrics=lambda *a:{}
    lib=core.Library()
    pl=core.Playlists(lib)
    from app import widgets
    ff=core.ffmpeg_exe()
    song=Path(temp)/'source.mp3'
    subprocess.run([ff,'-v','error','-f','lavfi','-i','sine=frequency=420:duration=5','-y',str(song)],check=True)
    image=QImage(75,75,QImage.Format.Format_RGB32)
    image.fill(0xffdf2431)
    image.save(str(Path(temp)/'cover.jpg'))
    pic=(Path(temp)/'cover.jpg').read_bytes()
    class FakeProvider:
        def __init__(self,options,meter):
            self.options=options
            self.meter=meter
        def __enter__(self):
            return self
        def __exit__(self,*args):
            pass
        def extract_info(self,url,download):
            assert url.startswith('https://soundcloud.com/band/')
            assert download
            path=Path(self.options['paths']['home'])/'media.mp3'
            shutil.copy2(song,path)
            return dict(title='Band - Cloud [HD]',artist='Band',release_date='20240923',album='Test')
    files=[]
    for i,kind in enumerate(['mp3','mp4','wav']):
        key=f'sc_3{i}'
        url=f'https://soundcloud.com/band/track{i}'
        t=core.StreamTrack(id=key,title='Band - Cloud [HD]',url=url,duration=5)
        t.thumb=pic
        w=core.DownloadWorker(key,kind,title=t.title)
        w.track=t
        with patch.object(core,'media_client',lambda base,options,meter:FakeProvider(options,meter)):
            w.run()
        assert w.saved_path,w.error
        path=Path(w.saved_path)
        lib.note_download(t,path)
        lib.refresh()
        assert lib.saved_path(t)==path
        assert core.video_id_of(path)==key
        assert metadata.art(mutagen.File(path))
        assert lib.names(path)==('Cloud','Band'),lib.names(path)
        assert not widgets.cover_raw(path).isNull()
        files.append(path)
    wav=mutagen.File(files[-1])
    assert (wav.info.sample_rate,wav.info.channels,wav.info.bits_per_sample)==(44100,1,24)
    assert metadata.read(wav)==dict(title='Cloud',artist='Band',album='Test',date='2024')
    assert files[-1] in lib.song_groups()[0]
    lib.catalog.pop('source_ids',None)
    lib._confirmed.clear()
    lib.index_sources(lib._versions,{p:core.video_id_of(p) for p in lib.missing_source_tags()})
    assert lib.saved_path(t)==files[-1] and lib.skip_download(t,'wav',True)
    print('PASS SoundCloud provider fixture through MP3, MP4 and WAV, source ID, art and tags')
    first=core.Engine(lib)
    first.queue=files
    first._load(0,False,1734)
    pump(380)
    assert abs(first.player.position()-1734)<5,first.player.position()
    first.shutdown()
    win=window.MainWindow()
    win.show()
    pump(320)
    engine=win.engine
    assert engine.current==files[0] and not engine.player.isPlaying()
    assert abs(engine.player.position()-1734)<5,engine.player.position()
    assert not win.bottom.art.pixmap().isNull()
    win.open_mini()
    assert not win.mini._raw.isNull()
    win.close_mini()
    win.open_now_playing()
    pump(300)
    assert not win.np.thumb.pixmap().isNull()
    win.np.toggle_panel('queue')
    pump(100)
    assert win.np.queue.index==0
    win.np.close_panel()
    wait_for(lambda:not getattr(win,'analyzing',False))
    print('PASS native pause and resume across restart, mini and expanded cover, queue')
    win.hide()
    engine.shutdown()
    engine.clear()
    first.clear()
    for w in list(win._threads):
        w.wait(5000)
    first.deleteLater()
    win.engine.deleteLater()
    win.deleteLater()
    pump(130)
    assert not errors
    app.shutdown()

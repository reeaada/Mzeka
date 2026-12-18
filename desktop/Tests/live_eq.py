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
    core.fetch_cover=lambda *a:False
    core.fetch_lyrics=lambda *a:{}
    from array import array
    from time import perf_counter
    from PySide6.QtMultimedia import QMediaDevices
    tone=array('f',[math.sin(math.tau*62*(i//2)/48000)*.10 for i in range(1024)]).tobytes()
    processor=audio.Equalizer(None)
    def level():
        for _ in range(20):
            data=array('h',processor.render(tone))
        return math.sqrt(sum(x*x for x in data)/len(data))
    flat=level()
    processor.setting=(0,tuple(audio.PRESETS['Bass Boost']))
    bass=level()
    assert bass>flat*1.3,(flat,bass)
    processor.setting=(12,(12,)*10)
    assert max(abs(x) for x in array('h',processor.render(tone)))<=29210
    print('PASS 62 Hz bass boost, peak limit',round(flat),round(bass))
    lib=core.Library()
    ff=core.ffmpeg_exe()
    song=core.LIBRARY_DIR/'2R - Live test.wav'
    subprocess.run([ff,'-v','error','-f','lavfi','-i','sine=frequency=62:duration=24','-y',str(song)],check=True)
    pic=QImage(1280,720,QImage.Format.Format_RGB32)
    pic.fill(0xff252525)
    from PySide6.QtGui import QPainter,QColor
    paint=QPainter(pic)
    paint.fillRect(280,0,720,720,QColor('#9a2222'))
    paint.end()
    core.cover_path(song).parent.mkdir(parents=True,exist_ok=True)
    assert pic.save(str(core.cover_path(song)))
    win=window.MainWindow()
    win.resize(1366,745)
    win.show()
    e=win.engine
    e.set_volume(0)
    e.queue=[song]
    e._load(0,False,1200)
    pump(240)
    win.open_now_playing()
    pump(350)
    view=win.np
    view.tab_eq.click()
    pump(100)
    panel=view.equalizer
    assert panel and panel.isVisible()
    assert view.cover.width()==view.cover.height()
    art=view.cover.grab().toImage()
    assert art.pixelColor(14,art.height()//2).red()>125
    device=not QMediaDevices.defaultAudioOutput().isNull()
    if device:
        e.toggle()
        wait_for(lambda:e.player.position()>1375)
        previous=e.player.position()
    panel.preset.setCurrentText('Rock')
    assert e.cfg['enabled'] and e.cfg['preset']=='Rock'
    if device:
        wait_for(lambda:e.player.position()>previous+80)
        proc=e.player.feed.proc
        timings=[]
        for preset in ['Bass Boost','Vocal','Treble Boost','Flat','Classical','Electronic','Rock','Pop']:
            start=perf_counter()
            pos=e.player.position()
            panel.preset.setCurrentText(preset)
            new=audio.profile(e.cfg)
            assert e.cfg['preset']==preset
            wait_for(lambda:e.player.feed.eq.current==new)
            timings.append(round(1000*(perf_counter()-start)))
            pump(75)
            assert e.player.position()>=pos and e.player.feed.proc is proc
        panel.sliders[4].setValue(7)
        assert e.cfg['preset']=='Custom' and e.cfg['bands'][3]==7
        panel.enabled.setChecked(False)
        assert e.player.feed.proc is proc
        panel.preset.setCurrentText('Electronic')
        assert e.cfg['enabled'] and e.player.feed.proc is proc
        print('PASS live preset changes, same decoder, time until worker processed setting (ms)',timings)
        e.toggle()
    for width,height in [(1366,745),(940,650),(600,540)]:
        win.resize(width,height)
        pump(90)
        assert view.cover.width()==view.cover.height()
        assert view.eq_scroll.horizontalScrollBar().maximum()==0
        if len(sys.argv)>1:
            win.grab().save(str(Path(sys.argv[1])/f'eq-{width}.png'))
    view.tab_queue.click()
    assert view.panel_mode=='queue'
    view.tab_eq.click()
    assert view.panel_mode=='eq'
    view.close_panel()
    assert view.cover.width()==view.cover.height()
    popup=features.Sound(win)
    before=e.cfg
    popup.controls.preset.setCurrentText('Vocal')
    assert e.cfg['preset']=='Vocal'
    popup.reject()
    assert e.cfg==before
    wait_for(lambda:not getattr(win,'analyzing',False))
    win.hide()
    e.shutdown()
    e.clear()
    for w in list(win._threads):
        w.wait(5000)
    win.engine.deleteLater()
    win.deleteLater()
    pump(150)
    assert not errors,errors
    print('PASS cover crop, widths 600/940/1366, queue and EQ panel switching, cancel')
    app.shutdown()

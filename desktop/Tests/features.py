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
    win=window.MainWindow()
    win.show()
    lib=win.library
    engine=win.engine
    ff=core.ffmpeg_exe()
    root=Path(temp)/'External'
    music=root/'Album 2021'
    music.mkdir(parents=True)
    artwork=QImage(65,65,QImage.Format.Format_RGB32)
    artwork.fill(0xffe81111)
    assert artwork.save(str(music/'cover.jpg'))
    assert metadata.clean('Artist - Song (Official Video) [HD]')==('Song','Artist')
    songs=[]
    for i,ext in enumerate(['mp3','m4a','flac','wav','ogg']):
        path=music/f'Band - Song {i} [HD].{ext}'
        subprocess.run([ff,'-v','error','-f','lavfi','-i',f'sine=frequency={200+i*90}:duration=4','-y',str(path)],check=True)
        songs.append(path)
    extra=root/'Extra'
    extra.mkdir()
    shutil.copy2(songs[0],extra/'duplicate.mp3')
    roots={str(root):dict(copy=False,update=False)}
    before=catalog.digest(songs[0])
    tracks=scan(lib,roots)
    assert len(tracks)==5 and catalog.digest(songs[0])==before
    assert not lib.song_groups()[0]
    wait_for(lambda:not getattr(win,'analyzing',False))
    for i,path in enumerate(songs):
        metadata.import_file(path,path,True)
        data=mutagen.File(path)
        fields=metadata.read(data)
        assert fields==dict(title=f'Song {i}',artist='Band',date='2021',album='Album 2021'),fields
        assert metadata.art(data) and core.cache_embedded_cover(path)
        assert core.entry_to_track(core.track_entry(path))==path
    (extra/'duplicate.mp3').unlink()
    assert len(scan(lib,roots))==5
    assert len(scan(lib,roots))==5
    copyroot=Path(temp)/'Clone'
    copyroot.mkdir()
    copied=copyroot/'Copied.wav'
    shutil.copy2(songs[3],copied)
    metadata.write(copied,dict(title='New title'),None)
    roots[str(copyroot)]=dict(copy=True,update=True)
    assert len(scan(lib,roots))==6 and copied.exists()
    assert len(scan(lib,roots))==6 and (core.LIBRARY_DIR/'Copied.wav').is_file()
    print('PASS 5 input formats, tag/art round trips, rescan, folder copy and reference')
    gain=catalog.analyze(ff,songs[2])
    assert math.isfinite(gain)
    popup=features.Sound(win)
    dialog=popup.controls
    dialog.enabled.setChecked(True)
    dialog.normalize.setChecked(True)
    dialog.fade.setValue(2)
    for preset in audio.PRESETS:
        dialog.preset.setCurrentText(preset)
        cfg=dialog.values()
        assert cfg['bands']==audio.PRESETS[preset]
        data=subprocess.run(audio.command(ff,str(songs[3]),3100),capture_output=True,check=True)
        processor=audio.Equalizer(audio.profile(cfg,gain))
        assert len(processor.render(data.stdout))>150000
    dialog.sliders[1].setValue(-3)
    assert dialog.values()['preset']=='Custom'
    popup.accept()
    assert audio.settings(catalog.load(lib.catalog_file))==dialog.values()
    print('PASS loudness and 8 live EQ presets plus Custom')
    win.sidebar.buttons[2].click()
    pump(100)
    assert win.media.rows.live
    row=next(iter(win.media.rows.live.values()))
    liked=row.path
    row.heart.click()
    pl=win.playlists
    assert pl.tracks(catalog.LIKED)==[liked]
    pl.create('List')
    pl.add_many('List',songs)
    assert pl.tracks('List')==songs
    win.open_playlist('List')
    for key,_ in catalog.SORTS:
        pl.set_sort('List',key)
        assert len(win.lists.paths)==5
        assert set(catalog.sort_items(win,list(pl.data),key,grid=True))==set(pl.data)
    pl.set_sort('List','manual')
    assert win.lists.paths==songs
    win.lists.show_all()
    pump(120)
    engine.queue=songs[:3]
    engine._load(0,False,1321)
    engine.set_volume(53)
    engine.toggle_shuffle()
    engine.cycle_repeat()
    engine.enqueue(songs[4],True)
    engine.enqueue(songs[3])
    win.toggle_queue()
    pump(100)
    assert engine._next_index(True)==1
    engine.move(1,4)
    assert engine._next_index(True)==4
    engine.remove(1)
    assert engine._next_index(True)==3
    engine.seek(1765)
    engine.save()
    clone=core.Engine(lib)
    clone.restore()
    assert (clone.queue,clone.current,clone.volume,clone.repeat,clone.shuffle)==(engine.queue,songs[0],53,1,True)
    assert not clone.player.isPlaying() and clone.player.position()==1765,clone.player.position()
    assert clone._next_index(True)==3
    clone.clear()
    assert not clone.queue and clone.current is None
    engine.clear()
    # Step the two real deck volumes at fixed timestamps without a sound device.
    with patch.object(audio.Deck,'play',lambda self:None),patch.object(audio.Deck,'isPlaying',lambda self:True):
        engine.play_queue(songs,0)
        engine.repeat=1
        engine.shuffle=True
        engine.enqueue(songs[-1],True)
        engine._tick(2500)
        assert engine.current==songs[-1] and engine.tail
        engine._tick(750)
        assert abs(engine.tail.weight-.5)<.03 and abs(engine.player.weight-.5)<.03
        engine._tick(1700)
        assert not engine.tail and engine.player.weight==1.
        engine.repeat=2
        engine._tick(3100)
        assert engine.tail and engine.current==songs[-1]
        engine.clear()
    print('PASS crossfade routing, mix curve and repeat one')
    print('PASS native UI, likes, playlists, 9 sorts, queue, priority, shuffle, paused restore')
    track_info=dict(id='321',webpage_url='https://soundcloud.com/band/test',title='Band - Test [HD]',duration=4)
    result=[]
    with patch.object(yt_dlp.YoutubeDL,'extract_info',return_value=dict(entries=[track_info,track_info],title='Cloud')):
        w=core.SoundCloudWorker('https://soundcloud.com/band/sets/example')
        w.done.connect(lambda title,rows:result.extend(rows))
        w.failed.connect(lambda msg:errors.append(msg))
        w.run()
    assert len(result)==1,(errors,result)
    remote=core.entry_to_track(result[0])
    assert remote.id=='sc_321' and remote.url==track_info['webpage_url']
    remote.thumb=(music/'cover.jpg').read_bytes()
    row=window.ResultRow(track_info,lib,remote)
    pl.like(remote)
    for kind in ('mp3','mp4','wav'):
        target=Path(temp)/('output.'+kind)
        shutil.copy2(songs[{'mp3':0,'mp4':1,'wav':3}[kind]],target)
        metadata.tag_download(target,dict(album='Dream',release_year=2022),remote,remote.id,None)
        obj=mutagen.File(target)
        assert metadata.read(obj)==dict(title='Test',artist='Band',album='Dream',date='2022')
        assert metadata.art(obj) and core.video_id_of(target)==remote.id
    q=win.downloads
    attempts={}
    def simulate(w):
        key=w.track.key
        attempts[key]=attempts.get(key,0)+1
        QThread.msleep(120)
        if w.meter.cancelled.is_set():
            return
        if key=='sc_321' and attempts[key]==1:
            w.error='offline'
            return
        target=core.LIBRARY_DIR/(key+'.'+w.kind)
        shutil.copy2(songs[3 if w.kind=='wav' else 0],target)
        metadata.write(target,{},key=key)
        w.saved_path=str(target)
    group=[remote]+[core.StreamTrack(id=str(i),title=f'Test {i}') for i in range(6)]
    with patch.object(core.DownloadWorker,'run',simulate):
        assert q.add(group+[remote])==7
        wait_for(lambda:len(q.active)==3)
        assert len(q.items)==4
        win.transfer_button.click()
        q.cancel('0')
        q.cancel('5')
        wait_for(lambda:not q.running)
        assert q.jobs['0']['state']==q.jobs['5']['state']=='Cancelled'
        assert q.jobs['sc_321']['state']=='Failed'
        q.retry(remote.key)
        wait_for(lambda:not q.running)
        assert q.jobs[remote.key]['state']=='Done'
        assert not q.add([remote])
        assert pl.contains(catalog.LIKED,lib.saved_path(remote))
        old=lib.saved_path(remote)
        before=old.read_bytes()
        assert not q.add([remote],kind='wav')
        win.choose_download([remote],search=True)
        picker=win.findChildren(window.FormatPicker)[-1]
        assert set(picker.choices)=={'wav'}
        picker.choices['wav'].click()
        wait_for(lambda:not q.running)
        assert old.read_bytes()==before and lib.saved_path(remote).suffix=='.wav'
        assert not q.add([remote],kind='wav',search=True)
        group=[core.StreamTrack(id='batch'+str(i),title=f'Batch {i}') for i in range(4)]
        win.choose_download(group)
        picker=win.findChildren(window.FormatPicker)[-1]
        assert set(picker.choices)=={'mp3','wav','mp4'}
        picker.choices['wav'].click()
        assert len(q.active)<=3
        wait_for(lambda:not q.running)
        assert all(q.jobs[t.key]['kind']=='wav' and q.jobs[t.key]['state']=='Done' for t in group)
        assert not q.add(group,kind='wav')
        print('PASS WAV picker, separate WAV copy, batch, duplicate prevention')
    print('PASS simulated SoundCloud set, download tags, bounded manager, cancel, retry and skip')
    win.download_panel.hide()
    wait_for(lambda:not getattr(win,'analyzing',False))
    assert lib.catalog.get('gain')
    win._quitting=True
    win.lib_timer.stop()
    win.cover_timer.stop()
    wait_for(lambda:not win._threads and not win.search.threads)
    pump(100)
    win.hide()
    win.engine.shutdown()
    clone.deleteLater()
    row.deleteLater()
    win.engine.deleteLater()
    win.deleteLater()
    pump(150)
    assert not errors,errors
    print('PASS no GUI callback exceptions')
    app.shutdown()
    print('PASS Qt shutdown')

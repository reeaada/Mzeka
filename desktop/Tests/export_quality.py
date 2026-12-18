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
    from app import export_media,transfers,metadata
    from yt_dlp import YoutubeDL
    from yt_dlp.networking.common import Response
    from io import BytesIO
    import subprocess,mutagen,shutil,hashlib
    from unittest.mock import patch
    from time import perf_counter
    app=QApplication([])
    ff=core.ffmpeg_exe()
    root=Path(temp)
    def ffmpeg(*args):
        return subprocess.run([ff,'-nostdin','-loglevel','error','-y',*args],
                              check=True,stdout=subprocess.PIPE).stdout
    def choose(kind, extra=()):
        with YoutubeDL(dict(quiet=True,no_warnings=True,**export_media.options(kind))) as ydl:
            streams=[dict(url='https://example.com/'+ext,ext=ext,**kw) for ext,kw in [
                ('m4a',dict(format_id='aac',vcodec='none',acodec='mp4a.40.2',abr=128)),
                ('webm',dict(format_id='opus',vcodec='none',acodec='opus',abr=160)),
                ('mp4',dict(format_id='hd',acodec='none',vcodec='h264',height=1080,width=1920)),
                ('webm',dict(format_id='uhd',acodec='none',vcodec='vp9',height=2160,width=3840))]]
            streams.extend(dict(url='https://example.com/original', vcodec='none', **kw) for kw in extra)
            info=ydl.process_ie_result(dict(id='demo',title='demo',formats=streams,extractor='test',
                   extractor_key='Test',webpage_url='https://example.com/x'),download=False)
            return info
    selected=choose('mp4')
    assert selected['height']==2160 and selected['acodec']=='opus',selected['format_id']
    assert choose('mp3')['abr']==160
    print('PASS uncapped 2160p + 160 kbps stream over 1080p + 128 kbps')
    assert choose('wav')['acodec']=='opus'
    for lossless in [dict(acodec='flac',ext='flac'),dict(ext='wav'),dict(ext='m4a',acodec='alac')]:
        assert choose('wav',[dict(format_id='lossless',**lossless)])['format_id']=='lossless'
    print('PASS WAV prefers lossless sources and falls back to best audio')
    hi=root/'hi'
    hi.mkdir()
    source=hi/'media.flac'
    ffmpeg('-f','lavfi','-i','aevalsrc=0.47*sin(2*PI*443*t)|0.66*sin(2*PI*290*t):s=96000:d=1',
           '-sample_fmt','s32',str(source))
    output=export_media.finish(ff,hi,'wav',{'acodec':'flac'},False,transfers.Meter('wav'))
    audio=mutagen.File(output).info
    assert (audio.bits_per_sample,audio.sample_rate,audio.channels)==(24,96000,2)
    def pcm(p):
        return ffmpeg('-i',str(p),'-map','0:a:0','-c:a','pcm_s32le','-f','s32le','-')
    assert pcm(source)==pcm(output)
    source.unlink()
    before=output.read_bytes()
    with patch.object(export_media,'run_ffmpeg',side_effect=AssertionError('Unneeded encoding')):
        assert export_media.finish(ff,hi,'wav',{},True,transfers.Meter('wav'))==output
    assert output.read_bytes()==before
    print('PASS 24-bit 96 kHz stereo is sample-identical and original WAV bypasses conversion')
    raw=root/'media.wav'
    ffmpeg('-f','lavfi','-i','sine=frequency=490:duration=7','-ac','2','-ar','44100',str(raw))
    start=perf_counter()
    mp3=export_media.finish(ff,root,'mp3',{},False,transfers.Meter('mp3'))
    sec=perf_counter()-start
    # Mutagen derives average bitrate from frame sizes, e.g. 319999 bps for 320k CBR.
    from mutagen.mp3 import BitrateMode
    audio=mutagen.File(mp3).info
    assert audio.bitrate_mode==BitrateMode.CBR and round(audio.bitrate/1000)==320
    print('PASS 7 s WAV converted to 320 kbps MP3 in',round(sec,3),'seconds')
    with patch.object(export_media,'run_ffmpeg',side_effect=AssertionError('Unneeded encoding')):
        assert export_media.finish(ff,root,'mp3',{},False,transfers.Meter('mp3'))==mp3
    video=root/'video'
    video.mkdir()
    src=video/'media.mkv'
    ffmpeg('-f','lavfi','-i','color=c=red:s=320x200:r=25:duration=1','-i',str(raw),'-shortest',
           '-c:v','libx264','-preset','ultrafast','-c:a','aac',str(src))
    mp4=export_media.finish(ff,video,'mp4',{},False,transfers.Meter('mp4'))
    def videohash(p):
        return ffmpeg('-i',str(p),'-map','0:v:0','-c:v','copy','-f','hash','-')
    assert videohash(src)==videohash(mp4)
    assert mutagen.File(mp4).info.length>0
    print('PASS MP4 remux has identical encoded video payload')
    body=bytes(range(256))*32000
    class Server:
        def __init__(self):
            self.spans=[]
        def urlopen(self,request):
            a,b=map(int,request.headers['Range'].split('=')[1].split('-'))
            self.spans.append((a,b))
            data=body[a:b+1]
            return Response(BytesIO(data),request.url,dict({
                'Content-Range':f'bytes {a}-{b}/{len(body)}',
                'Content-Length':str(len(data)),'ETag':'"demo"'}),status=206)
    client=Server()
    dest=root/'parts'
    meter=transfers.Meter('mp4')
    assert transfers._parallel(client,str(dest),dict(url='https://example.com/media',filesize=len(body)),meter)
    assert dest.read_bytes()==body and len(client.spans)==6
    print('PASS six simultaneous ranges, byte-for-byte transfer')
    app.shutdown()

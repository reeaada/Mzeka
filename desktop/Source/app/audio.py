"""Two independent audio decks. Flat playback uses Qt, processed PCM uses FFmpeg and QAudioSink."""
import os
import math
from array import array
import subprocess
import queue
import threading
from PySide6.QtCore import QObject, QTimer, QUrl, Signal, Qt
from PySide6.QtMultimedia import QAudioFormat,QAudioOutput,QAudioSink,QMediaPlayer

BANDS=(31,62,125,250,500,1000,2000,4000,8000,16000)
PRESETS={
    'Flat':[0]*10,
    'Bass Boost':[6,5,4,2,0,0,0,0,0,0],
    'Treble Boost':[0,0,0,0,0,1,2,4,5,6],
    'Vocal':[-3,-2,-2,0,2,4,4,2,0,-1],
    'Rock':[4,3,2,-1,-2,0,2,3,4,3],
    'Pop':[-1,1,3,4,3,0,-1,-1,1,2],
    'Electronic':[5,4,2,0,-2,1,0,2,4,4],
    'Classical':[3,2,1,0,-1,-1,0,1,2,3]
}

def settings(data):
    return dict(enabled=False,normalize=False,preamp=0,bands=[0]*10,preset='Flat',crossfade=0) | data.get('audio',{})

def profile(cfg, gain=0.):
    """A single immutable snapshot is exchanged between the UI and decoder threads."""
    db = gain if cfg['normalize'] else 0.
    if cfg['enabled']:
        return (db + cfg['preamp'], tuple(cfg['bands']))
    return (db, (0,)*10) if db else None


def command(exe,source,position):
    # A persistent decoder supplies float samples. The equalizer never seeks the source.
    cmd=[exe,'-nostdin','-hide_banner','-loglevel','error']
    if position:
        cmd.extend(['-ss',f'{position/1000:.3f}'])
    return cmd+['-i',source,'-vn','-map','0:a:0','-ac','2','-ar','48000','-f','f32le','pipe:1']


class Equalizer:
    """Stereo peaking filters with one octave between bands. Run only on the audio worker."""
    def __init__(self, setting):
        self.setting=setting
        self.current=None
        self.filters={}
        self.scale=1.
        self.ceiling=1.

    @staticmethod
    def coefficients(freq,db):
        a=10**(db/40)
        w=math.tau*freq/48000
        alpha=math.sin(w)/(2*math.sqrt(2))
        norm=1+alpha/a
        return ((1+alpha*a)/norm,-2*math.cos(w)/norm,(1-alpha*a)/norm,(1-alpha/a)/norm)

    def update(self,setting):
        db,bands=setting or (0,(0,)*10)
        self.scale=10**(db/20)
        self.filters={f:(value,self.coefficients(f,value),self.filters[f][2]
                         if f in self.filters and self.filters[f][0]==value else [0.,0.,0.,0.])
                      for f,value in zip(BANDS,bands) if value}
        self.current=setting

    def filtered(self,samples):
        for _,(b0,b1,b2,a2),state in self.filters.values():
            la,lb,ra,rb=state
            for i in range(0,len(samples),2):
                x=samples[i]
                y=x*b0+la
                la=(x-y)*b1+lb
                lb=x*b2-y*a2
                samples[i]=y
                x=samples[i+1]
                y=x*b0+ra
                ra=(x-y)*b1+rb
                rb=x*b2-y*a2
                samples[i+1]=y
            state[:]=la,lb,ra,rb
        if self.scale!=1.:
            samples=[v*self.scale for v in samples]
        return samples

    def render(self,raw):
        samples=array('f',raw).tolist()
        if not samples:
            return b''
        setting=self.setting
        if setting!=self.current:
            # Blend the old and new curves over one block to prevent clicks.
            old=self.filtered(samples.copy())
            self.update(setting)
            new=self.filtered(samples)
            n=max(1,len(new)//2-1)
            result=[x+(y-x)*((i//2)/n) for i,(x,y) in enumerate(zip(old,new))]
        else:
            result=self.filtered(samples)
        peak=max(abs(min(result)),abs(max(result)))
        # Linked stereo peak limiting with a slower release. Reserve about 1 dB of headroom.
        self.ceiling=min(1.,self.ceiling+.035,.89125/max(peak,.000001))
        scale=32767*self.ceiling
        return array('h',(int(s*scale) for s in result)).tobytes()


class Feed:
    """Read outside the GUI thread. A bounded queue applies backpressure to the decoder."""
    def __init__(self,cmd,setting):
        self.eq=Equalizer(setting)
        self.data=queue.Queue(2)
        self.closed=threading.Event()
        self.proc=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                      stdin=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        threading.Thread(target=self.pump,daemon=True).start()

    def pump(self):
        try:
            with self.proc.stdout as out:
                while not self.closed.is_set():
                    block=out.read(4096)
                    pcm=self.eq.render(block) if block else b''
                    while not self.closed.is_set():
                        try:
                            self.data.put(pcm,timeout=.1)
                            break
                        except queue.Full:
                            pass
                    if not block:
                        break
        finally:
            self.proc.wait()

    def close(self):
        self.closed.set()
        if self.proc.poll() is None:
            self.proc.kill()

class Deck(QObject):
    positionChanged=Signal(int)
    durationChanged=Signal(int)
    playing=Signal(bool)
    ended=Signal()
    failed=Signal(str)
    def __init__(self,engine):
        super().__init__(engine)
        self.engine=engine
        self.native=QMediaPlayer(self)
        self.audio=QAudioOutput(engine.device,self)
        self.native.setAudioOutput(self.audio)
        self.native.mediaStatusChanged.connect(self._status)
        self.native.durationChanged.connect(self.durationChanged.emit)
        self.native.positionChanged.connect(self._position)
        self.native.playingChanged.connect(self._playing)
        self.native.errorOccurred.connect(self._error)
        self.timer=QTimer(self)
        self.timer.setInterval(10)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self._write)
        self.feed=self.sink=None
        self.offset=self.hint=0
        self.graph=''
        self.pending=None
        self.weight=1.
        self.track=None
        self.url=QUrl()
        self.running=False
        self.apply_volume()

    def _playing(self,value):
        if not self.graph:
            self.playing.emit(value)
    def _position(self,value):
        if not self.graph and self.pending is None:
            self.positionChanged.emit(value)
    def _error(self,err,msg):
        if not self.graph:
            self.failed.emit(msg or 'Could not open this track.')
    def _status(self,status):
        if self.graph:
            return
        S=QMediaPlayer.MediaStatus
        if status==S.EndOfMedia:
            self.ended.emit()
        elif status in (S.LoadedMedia,S.BufferedMedia) and self.pending is not None:
            pos,self.pending=self.pending,None
            self.native.setPosition(pos)
            self.positionChanged.emit(pos)

    def source(self):
        return self.url

    def setSource(self,url):
        self.stop()
        self.native.setSource(QUrl())
        self.url=url
        self.pending=None
        self.offset=0
        self.graph=self.engine.graph_for(self.track) if not url.isEmpty() else ''
        if not self.graph or not self.hint:
            self.native.setSource(url)
        self.durationChanged.emit(self.duration())

    def duration(self):
        return self.native.duration() or self.hint

    def position(self):
        if self.pending is not None:
            return self.pending
        if not self.graph:
            return self.native.position()
        if self.sink:
            return self.offset+max(0,self.written-(self.sink.bufferSize()-self.sink.bytesFree()))//192
        return self.offset

    def setPosition(self,ms):
        ms=max(0,int(ms))
        if self.graph:
            resume=self.running
            self._reset()
            self.offset=ms
            if resume:
                self.play()
        elif self.native.isSeekable():
            self.pending=None
            self.native.setPosition(ms)
        else:
            self.pending=ms
        self.positionChanged.emit(ms)

    def isPlaying(self):
        return self.running if self.graph else self.native.isPlaying()
    def playbackState(self):
        return QMediaPlayer.PlaybackState.PlayingState if self.isPlaying() else QMediaPlayer.PlaybackState.PausedState

    def apply_volume(self):
        level=self.engine.volume/100 * self.weight
        self.audio.setVolume(level)
        if self.sink:
            self.sink.setVolume(level)

    def play(self):
        if self.url.isEmpty():
            return
        if not self.graph:
            self.native.play()
            return
        if self.running:
            return
        if self.sink:
            self.sink.resume()
        else:
            from .core import ffmpeg_exe
            fmt=QAudioFormat()
            fmt.setSampleRate(48000)
            fmt.setChannelCount(2)
            fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
            if not self.engine.device.isFormatSupported(fmt):
                return self._fallback()
            self.written=0
            self.block=b''
            self.eof=False
            self.sink=QAudioSink(self.engine.device,fmt,self)
            self.sink.setBufferSize(12288)
            self.io=self.sink.start()
            if self.io is None:
                return self._fallback()
            self.apply_volume()
            try:
                src=self.url.toLocalFile() if self.url.isLocalFile() else self.url.toString()
                self.feed=Feed(command(ffmpeg_exe(),src,self.offset),self.graph)
            except (OSError,TypeError):
                return self._fallback()
        self.running=True
        self.timer.start()
        self.playing.emit(True)

    def update_profile(self,setting):
        if self.graph:
            # Stay on the same decoder when bypassed until the next song.
            self.graph=setting or (0.,(0,)*10)
            if self.feed:
                self.feed.eq.setting=self.graph
            return True
        return not setting

    def _fallback(self):
        self._reset()
        self.graph=''
        self.pending=self.offset
        self.native.setSource(self.url)
        self.native.play()
        self.engine.status.emit('Audio effects unavailable on this source')

    def _write(self):
        while self.sink and self.sink.bytesFree()>=4 and not self.eof:
            if not self.block:
                try:
                    self.block=self.feed.data.get_nowait()
                except queue.Empty:
                    break
                if not self.block:
                    self.eof=True
                    break
            n=self.io.write(self.block[:self.sink.bytesFree()//4*4])
            if n<=0:
                break
            self.block=self.block[n:]
            self.written+=n
        if not self.sink:
            return
        if self.eof and not self.written:
            return self._fallback()
        if self.eof and (self.sink.bytesFree()>=self.sink.bufferSize() or self.sink.state().name=='IdleState'):
            self._reset()
            self.ended.emit()
            return
        self.positionChanged.emit(self.position())

    def pause(self):
        if self.graph:
            if self.sink:
                self.timer.stop()
                self.sink.suspend()
            self.running=False
            self.playing.emit(False)
        else:
            self.native.pause()

    def _reset(self):
        self.timer.stop()
        self.running=False
        if self.feed:
            self.feed.close()
            self.feed=None
        if self.sink:
            self.sink.reset()
            self.sink.deleteLater()
            self.sink=None

    def stop(self):
        self._reset()
        self.native.stop()
        self.offset=0
        self.pending=None

    def dispose(self):
        self.stop()
        self.native.setSource(QUrl())
        self.deleteLater()

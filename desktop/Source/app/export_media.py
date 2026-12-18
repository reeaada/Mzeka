"""Download the best available streams and avoid redundant conversion passes."""
import os
from pathlib import Path
import subprocess


FORMATS = ('mp3', 'wav', 'mp4')


def options(kind,soundcloud=False):
    if kind not in FORMATS:
        raise ValueError('Choose MP3, WAV or MP4.')
    if kind=='wav':
        # SoundCloud originals may have an extension but no codec label.
        return {'format':("bestaudio[acodec~='^(?:flac|alac|pcm_|wavpack|ape|tta)']"
                          "/bestaudio[ext~='^(?:flac|wav|aiff|aif)$']"
                          "/bestaudio/best"),
                'format_sort':['quality','channels','abr','asr','acodec','br']}
    if kind=='mp3' or soundcloud:
        return {'format':'bestaudio/best',
                'format_sort':['quality','channels','abr','asr','acodec','br']}
    return {'format':'bestvideo+bestaudio/best','merge_output_format':'mp4',
            'format_sort':['res','fps','hdr:12','vcodec','quality','channels','abr','asr','br']}


def run_ffmpeg(exe,source,destination,meter,flags):
    cmd=[exe,'-nostdin','-hide_banner','-loglevel','error','-y','-i',str(source),
         *flags,'-map_metadata','-1',str(destination)]
    with subprocess.Popen(cmd,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,
                          creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as process:
        try:
            while True:
                meter.check()
                try:
                    _,err=process.communicate(timeout=.12)
                    break
                except subprocess.TimeoutExpired:
                    pass
        except BaseException:
            process.kill()
            process.communicate()
            raise
    if process.returncode:
        raise RuntimeError(err.decode(errors='replace').strip()[-240:] or 'Media conversion failed.')


def write_wav(exe, raw, out, info, meter):
    """Decode directly from the provider, preserving rate and channel layout."""
    if raw == out:
        from mutagen.wave import WAVE
        audio = WAVE(raw).info
        if audio.audio_format in (1, 3, 0xfffe):  # PCM, IEEE float, extensible
            return out
        # WAV may also carry compressed audio. Never feed FFmpeg its own output.
        raw = raw.rename(raw.with_name('original.wav'))
    meter.stage('Decoding WAV…')
    codec = (info.get('acodec') or '').lower()
    # Preserve high-precision PCM when the provider identifies it explicitly.
    pcm = {'pcm_f64': 'pcm_f64le', 'pcm_f32': 'pcm_f32le',
           'pcm_s32': 'pcm_s32le'}.get(codec[:7], 'pcm_s24le')
    if pcm == 'pcm_s24le' and (codec in ('alac','flac','wavpack','ape','tta')
                               or raw.suffix.lower() in ('.flac','.aif','.aiff','.wv','.ape','.tta')):
        # A lossless original may exceed 24 bits even when yt-dlp omits the depth.
        import mutagen
        try:
            media = mutagen.File(raw)
            if media is not None and getattr(media.info,'bits_per_sample',0) > 24:
                pcm = 'pcm_s32le'
        except (mutagen.MutagenError, OSError):
            pass  # Let FFmpeg try formats the tag reader does not recognize.
    run_ffmpeg(exe,raw,out,meter,['-vn','-map','0:a:0','-c:a',pcm])
    return out


def finish(exe,folder,kind,info,soundcloud,meter):
    """yt-dlp already merged split streams. Only process incompatible containers or codecs."""
    folder=Path(folder)
    out=folder/('media.'+kind)
    if kind not in FORMATS:
        raise ValueError('Choose MP3, WAV or MP4.')
    if out.exists() and kind!='wav':
        return out
    candidates=[p for p in folder.glob('media.*') if p.is_file() and p.suffix not in ('.part','.ytdl','.tmp')]
    if len(candidates)!=1:
        raise RuntimeError('The download did not produce a single complete media file.')
    raw=candidates[0]
    if kind=='wav':
        return write_wav(exe,raw,out,info,meter)
    codec=(info.get('acodec') or '').lower()
    if kind=='mp3':
        meter.stage('Converting to MP3…')
        audio=['-c:a','copy'] if codec.startswith('mp3') else ['-c:a','libmp3lame','-b:a','320k']
        run_ffmpeg(exe,raw,out,meter,['-vn','-map','0:a:0',*audio])
    else:
        meter.stage('Preparing MP4…')
        mapping=['-vn'] if soundcloud else ['-map','0:v:0','-c:v','copy']
        mapping+=['-map','0:a:0']
        try:
            run_ffmpeg(exe,raw,out,meter,[*mapping,'-c:a','copy'])
        except RuntimeError:
            # Unusual audio formats may be incompatible with MP4. Keep the video untouched.
            meter.check()
            run_ffmpeg(exe,raw,out,meter,[*mapping,'-c:a','aac','-b:a','320k'])
    return out

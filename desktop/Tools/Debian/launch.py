"""Desktop entry for the Mzeka Debian package. Setup always runs as the signed-in user."""
import contextlib
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
PINS = ROOT / 'runtime.lock'
IDENT = hashlib.sha256(PINS.read_bytes()).hexdigest()[:12] + '-' + sys.implementation.cache_tag
BASE = Path(os.environ.get('XDG_CACHE_HOME') or Path.home()/'.cache') / 'mzeka-desktop'
CACHE = BASE / 'linux-player'
RUNTIME = CACHE / IDENT
PYTHON = RUNTIME/'bin/python'
LOG = BASE/'setup.log'
MARK = 'mzeka-desktop-linux-runtime-1'
READY = RUNTIME/'.complete'


def paths():
    sys.path.insert(0, str(ROOT))
    sys.path.insert(1, str(ROOT/'shared'))
    if sys.version_info >= (3,11):
        sys.path.insert(2, str(ROOT/'py311'))


def environment():
    env = os.environ.copy()
    for key in ('PYTHONHOME','PYTHONPATH','QT_PLUGIN_PATH','QT_QPA_PLATFORM_PLUGIN_PATH',
                'QML2_IMPORT_PATH','QT_QPA_PLATFORMTHEME','VIRTUAL_ENV'):
        env.pop(key, None)
    env['PATH'] = os.pathsep.join([str(RUNTIME/'bin'), '/usr/bin', '/bin', env.get('PATH','')])
    env['PIP_CONFIG_FILE'] = os.devnull
    return env


def run_player(probe):
    paths()
    if probe:
        if not (os.getenv('DISPLAY') or os.getenv('WAYLAND_DISPLAY')):
            os.environ['QT_QPA_PLATFORM']='offscreen'
        from PySide6.QtWidgets import QApplication
        from PySide6.QtMultimedia import QMediaPlayer
        from PySide6.QtGui import QImageReader
        import mutagen, yt_dlp, yt_dlp_ejs
        from app import core, theme, window
        application = QApplication([])
        player = QMediaPlayer()
        if not player.isAvailable():
            raise RuntimeError('Qt could not load an audio backend.')
        if theme.app_icon().isNull() or not {b'jpeg',b'png'} <= {bytes(f) for f in QImageReader.supportedImageFormats()}:
            raise RuntimeError('The bundled image readers could not be loaded.')
        if not core.ffmpeg_exe() or not shutil.which('ffprobe'):
            raise RuntimeError('Missing FFmpeg. Reinstall the ffmpeg system package.')
        node = core.js_runtimes().get('node', {}).get('path')
        if not node:
            raise RuntimeError('No compatible JavaScript runtime was found.')
        v = subprocess.check_output([node, '--version'], timeout=12, text=True).strip()
        if int(v.lstrip('v').split('.')[0]) < 20:
            raise RuntimeError('The JavaScript runtime is outdated.')
        print('Mzeka',core.APP_VERSION,'ready. Node.js',v)
        return
    from main import main
    sys.argv = ['mzeka-desktop']
    main()


def owned(folder):
    try:
        return (not folder.is_symlink() and folder.is_dir() and folder.stat().st_uid == os.getuid()
                and (folder/'.owner').read_text(encoding='ascii') == MARK)
    except OSError:
        return False


def ready():
    try:
        return (owned(RUNTIME) and PYTHON.is_file() and (RUNTIME/'bin/node').is_file()
                and READY.read_text(encoding='ascii') == IDENT)
    except OSError:
        return False


def drop(folder):
    if folder.parent != CACHE or not owned(folder) or CACHE.is_symlink():
        raise RuntimeError('This folder was not created by Mzeka setup.')
    shutil.rmtree(folder)


@contextlib.contextmanager
def locked():
    import fcntl
    BASE.mkdir(parents=True, exist_ok=True)
    if CACHE.is_symlink():
        raise RuntimeError('Mzeka needs a private setup folder.')
    CACHE.mkdir(exist_ok=True)
    with (BASE/'linux.lock').open('a') as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError('Mzeka setup is already running. Wait for it to finish.') from None
        yield


class Cancelled(Exception):
    pass


def prepare(emit, stop):
    with locked():
        if ready():
            return
        if RUNTIME.exists():
            drop(RUNTIME)
        if shutil.disk_usage(CACHE).free < 1500 * 1024 * 1024:
            raise RuntimeError('Free at least 1.5 GB on your home drive and try again.')
        RUNTIME.mkdir()
        (RUNTIME/'.owner').write_text(MARK,encoding='ascii')
        downloads = CACHE / ('downloads-' + IDENT)
        downloads.mkdir(exist_ok=True)
        if downloads.is_symlink():
            raise RuntimeError('Invalid Mzeka download folder.')
        (downloads/'.owner').write_text(MARK,encoding='ascii')
        with LOG.open('w', encoding='utf-8') as log:
            def call(command):
                if stop.is_set():
                    raise Cancelled
                proc = subprocess.Popen(command,env=environment(),stdout=log,stderr=subprocess.STDOUT,
                                        cwd=ROOT,stdin=subprocess.DEVNULL)
                while proc.poll() is None:
                    if stop.wait(0.15):
                        proc.terminate()
                        try:
                            proc.wait(5)
                        except subprocess.TimeoutExpired:
                            proc.kill()
                            proc.wait()
                        raise Cancelled
                if proc.returncode:
                    raise RuntimeError('Check your connection and available disk space, then try again.')

            emit(3,'Preparing your account')
            call([sys.executable,'-I','-B','-m','venv','--system-site-packages',str(RUNTIME)])
            pip = [str(PYTHON),'-I','-B','-m','pip','--isolated','--disable-pip-version-check','--no-cache-dir']
            steps = [(10,'Setting up Qt bindings'),(15,'Downloading the interface'),
                     (39,'Downloading playback components'),(72,'Downloading the JavaScript runtime')]
            pins = [s for s in PINS.read_text(encoding='ascii').splitlines() if s.strip()]
            if len(pins) != len(steps):
                raise RuntimeError('The package list is incomplete. Reinstall Mzeka Desktop.')
            for (percent, label), pin in zip(steps, pins):
                emit(percent,label)
                one = RUNTIME/'component.txt'
                one.write_text(pin+'\n', encoding='ascii')
                call(pip+['download','--index-url','https://pypi.org/simple','--timeout','90',
                          '--dest',str(downloads),'--only-binary=:all:','--require-hashes',
                          '--no-deps','-r',str(one)])
            emit(88,'Verifying and installing components')
            call(pip+['install','--no-index','--find-links',str(downloads),'--require-hashes',
                      '--only-binary=:all:','--ignore-installed','--no-deps','--no-compile','-r',str(PINS)])
            # The CLI shim isn't needed. Expose the wheel's native Node executable only to Mzeka.
            node = next((p for p in (RUNTIME/'lib').glob('python*/site-packages/nodejs_wheel*/**/node')
                         if p.is_file() and not p.is_symlink()),None)
            if not node:
                raise RuntimeError('The JavaScript component is missing. Please retry setup.')
            node.chmod(0o755)
            (RUNTIME/'bin/node').symlink_to(node)
            if sys.version_info < (3,11):
                emit(94,'Installing the compatible online player')
                call(pip+['install','--index-url','https://pypi.org/simple','--timeout','90',
                          '--only-binary=:all:','--no-compile','yt-dlp[default]==2026.7.4'])
            emit(97,'Checking the player and audio tools')
            call([str(PYTHON),'-I','-B',str(ROOT/'launch.py'),'--probe'])
            if stop.is_set():
                raise Cancelled
            drop(downloads)
            READY.write_text(IDENT,encoding='ascii')
            emit(100,'Opening Mzeka')


def cli():
    import argparse
    import threading
    options = argparse.ArgumentParser(prog='mzeka-desktop')
    actions = options.add_mutually_exclusive_group()
    actions.add_argument('--prepare', action='store_true',help='prepare the player without opening it')
    actions.add_argument('--check', action='store_true',help='check the installed player offline')
    actions.add_argument('--clear-runtime', action='store_true',help='discard Mzeka runtime files only')
    actions.add_argument('--version',action='version',version='Mzeka Desktop 0.0.23')
    args = options.parse_args()
    if os.geteuid() == 0:
        raise SystemExit('Open Mzeka as your normal desktop user.')
    os.umask(0o077)
    if args.clear_runtime:
        with locked():
            for folder in CACHE.iterdir():
                if owned(folder):
                    drop(folder)
        print('Removed Mzeka runtime files. Music, playlists and settings are unchanged.')
        return 0
    if args.check:
        if not ready():
            raise SystemExit("Run mzeka-desktop --prepare first.")
        return subprocess.call([str(PYTHON),'-I','-B',str(ROOT/'launch.py'),'--probe'],env=environment())
    if not ready():
        if args.prepare:
            prepare(lambda p,s:print(f'{p}%  {s}',flush=True),threading.Event())
        else:
            paths()
            from setup_ui import install
            if not install(prepare, Cancelled, LOG):
                return 0
    if args.prepare:
        return 0
    dest = BASE/'player.log'
    with dest.open('w',encoding='utf-8') as log:
        code = subprocess.call([str(PYTHON),'-I','-B',str(ROOT/'launch.py'),'--player'],
                               env=environment(),cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
    if code:
        print(dest.read_text(errors='replace')[-1500:],file=sys.stderr)
        if os.getenv('DISPLAY') or os.getenv('WAYLAND_DISPLAY'):
            paths()
            from setup_ui import problem
            problem(dest)
    return code


if __name__=='__main__':
    if sys.argv[1:] in (['--probe'],['--player']):
        run_player(sys.argv[1]=='--probe')
    else:
        try:
            sys.exit(cli())
        except (RuntimeError,OSError) as e:
            raise SystemExit(f'{e}\nSee {LOG} for setup details.') from None

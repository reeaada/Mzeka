"""Exercise first-run UI, fail/retry, cache ownership and offline restart without external requests."""
import os,sys,tempfile,threading
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
import tkinter as tk

root=Path(sys.argv[1]).resolve()/'usr/share/mzeka-desktop'
sys.path.insert(0,str(root))
with tempfile.TemporaryDirectory() as td:
    os.environ.update(HOME=td,USERPROFILE=td,XDG_CACHE_HOME=td)
    import launch,setup_ui
    attempts=[]
    def job(emit,cancel):
        attempts.append('run')
        emit(25,'Processing')
        if len(attempts)==1:
            raise RuntimeError('Connection lost')
        emit(100,'Done')

    old=tk.Tk
    class Harness(old):
        def __init__(self,*a,**kw):
            super().__init__(*a,**kw)
            self.withdraw()
            self.after(50,self.step)
            self.after(4000,self.destroy)
        def destroy(self):
            for callback in self.tk.call('after','info'):
                self.after_cancel(callback)
            super().destroy()
        def step(self):
            buttons=[]
            def walk(w):
                for child in w.winfo_children():
                    if isinstance(child,tk.Button):buttons.append(child)
                    walk(child)
            walk(self)
            for b in buttons:
                if b['text'] in ('Set up Mzeka','Retry') and str(b['state'])=='normal':
                    b.invoke()
            self.after(80,self.step)
    with patch.object(tk,'Tk',Harness):
        assert setup_ui.install(job,launch.Cancelled,launch.LOG)
        assert len(attempts)==2
    print('Setup UI: Tk images, download, error and retry controls passed (mock transfers).')
    class Cancel(Harness):
        def step(self):
            if not attempts:
                super().step()
            else:
                def walk(w):
                    for child in w.winfo_children():
                        if isinstance(child,tk.Button) and child['text']=='Cancel':
                            child.invoke()
                        walk(child)
                walk(self)
    def cancel_job(emit,stop):
        attempts.append('cancel')
        if stop.wait(2):raise launch.Cancelled
    attempts.clear()
    with patch.object(tk,'Tk',Cancel):
        assert not setup_ui.install(cancel_job,launch.Cancelled,launch.LOG)
        assert attempts==['cancel']
    print('Cancel passed.')
    launch.BASE.mkdir()
    launch.CACHE.mkdir()
    existing=launch.CACHE/'keep'
    existing.mkdir()
    song=Path(td)/'Music/Sonora/keep.mp3'
    song.parent.mkdir(parents=True)
    song.write_text('saved')
    lists=Path(td)/'.sonora/playlists.json'
    lists.parent.mkdir(parents=True)
    lists.write_text('[]')
    commands=[]
    class Proc:
        returncode=0
        def __init__(self,cmd,**kw):
            commands.append(cmd)
            if 'venv' in cmd:
                launch.PYTHON.parent.mkdir(parents=True)
                launch.PYTHON.touch()
            if 'install' in cmd and '--no-index' in cmd:
                node=launch.RUNTIME/'lib/python3.12/site-packages/nodejs_wheel/bin/node'
                node.parent.mkdir(parents=True)
                node.touch()
        def poll(self):
            return self.returncode
    def fake_link(self,dest):
        assert dest.is_file()
        self.touch()
    def emit(n,s):
        pass
    with patch.object(launch,'locked',nullcontext),patch.object(launch.subprocess,'Popen',Proc),patch.object(Path,'symlink_to',fake_link),patch.object(os,'getuid',lambda:launch.CACHE.stat().st_uid,create=True),patch.object(os,'geteuid',lambda:1000,create=True),patch.object(launch.shutil,'disk_usage',lambda p:SimpleNamespace(free=5*1024**3)):
        launch.prepare(emit,threading.Event())
        assert launch.ready()
        count=len(commands)
        assert sum('download' in x for x in commands)==4
        launch.prepare(emit,threading.Event())
        assert len(commands)==count
        sys.argv=['mzeka-desktop','--clear-runtime']
        assert launch.cli()==0
        assert existing.exists() and song.read_text()=='saved' and lists.read_text()=='[]'
        assert not launch.RUNTIME.exists()
    print('Passed simulated setup commands, no second-run download, cache cleanup and preservation of personal files.')

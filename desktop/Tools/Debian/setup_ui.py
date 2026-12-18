"""Graphical first launch for the Mzeka Linux package."""
from pathlib import Path
import queue
import threading
import tkinter as tk
from tkinter import messagebox

HERE = Path(__file__).resolve().parent
BG, FG, SOFT, RED = '#151515','#fafafa','#c6c6c6','#e8000b'


def problem(log):
    win = tk.Tk()
    win.withdraw()
    messagebox.showerror('Mzeka Desktop',
        'Mzeka could not start. Close the player, run mzeka-desktop --clear-runtime in a terminal and reopen it.\n\nDetails in '+str(log),parent=win)
    win.destroy()


def install(prepare, cancelled, logfile):
    win = tk.Tk(className='Mzeka')
    win.title('Mzeka Desktop Setup')
    win.configure(bg=BG)
    win.resizable(False,False)
    icon=tk.PhotoImage(file=str(HERE/'icon.png'))
    win.iconphoto(True,icon)
    art=tk.PhotoImage(file=str(HERE/'banner.png'))
    header=tk.Canvas(win,bg=BG,height=148,width=560,highlightthickness=0)
    header.pack(fill='x')
    body=tk.Frame(win,bg=BG,padx=28,pady=23)
    body.pack(fill='both',expand=True)
    def label(text,size=11,color=SOFT,bold=False):
        widget=tk.Label(body,text=text,fg=color,bg=BG,anchor='w',justify='left',
                        font=('Sans',size,'bold' if bold else 'normal'),wraplength=508)
        widget.pack(fill='x',pady=(0,10))
        return widget
    title=label('Finish setting up Mzeka',17,FG,True)
    info=label('Download the player components for this account. You’ll need internet access and 1.5 GB of free space for setup. Once it’s ready, local music works offline.')
    track=tk.Canvas(body,height=5,bg='#383838',highlightthickness=0)
    track.pack(fill='x',pady=(7,14))
    status=label('One-time download from PyPI',10)
    bottom=tk.Frame(body,bg=BG)
    bottom.pack(fill='x',pady=(9,0))
    tk.Label(bottom,text='v0.0.23   /   Linux x64',bg=BG,fg=SOFT,font=('Sans',9)).pack(side='left')
    def button(text,color,command):
        btn=tk.Button(bottom,text=text,font=('Sans',10,'bold'),bg=color,fg=FG,
            activebackground='#4a4a4a' if color!=RED else '#ff2330',activeforeground='white',
            cursor='hand2',borderwidth=0,highlightthickness=1,highlightbackground=BG,
            padx=19,pady=9,command=command)
        btn.pack(side='right',padx=(9,0))
        return btn
    events=queue.Queue()
    stop=threading.Event()
    state={'active':False,'finished':False}

    def cancel():
        if state['active']:
            stop.set()
            status.config(text='Stopping setup…')
            back.config(state='disabled')
        else:
            win.destroy()

    def worker():
        try:
            prepare(lambda n,t:events.put((n,t)),stop)
        except cancelled:
            events.put(('exit',None))
        except Exception as err:
            events.put(('error',str(err)))
        else:
            events.put(('done',None))

    def poll():
        while True:
            try:
                action,text=events.get_nowait()
            except queue.Empty:
                break
            if action in ('done','exit'):
                state['finished']=action=='done'
                win.destroy()
                return
            if action=='error':
                state['active']=False
                title.config(text='Setup paused')
                info.config(text=text)
                status.config(text='Details in '+str(logfile))
                back.config(state='normal')
                start.config(state='normal',text='Retry')
                return
            if not stop.is_set():
                status.config(text=text+'…')
            track.delete('all')
            track.create_rectangle(0,0,int(track.winfo_width()*action/100),5,fill=RED,outline='')
        win.after(100,poll)

    def begin():
        if state['active']:
            return
        state['active']=True
        stop.clear()
        title.config(text='Setting up Mzeka')
        info.config(text='This can take a few minutes. If you cancel, completed downloads will be reused next time.')
        start.config(state='disabled')
        threading.Thread(target=worker,daemon=True).start()
        win.after(80,poll)

    start=button('Set up Mzeka',RED,begin)
    back=button('Cancel','#303030',cancel)
    win.protocol('WM_DELETE_WINDOW',cancel)
    win.bind('<Escape>',lambda event:cancel())
    win.bind('<Return>',lambda event:begin())
    header.bind('<Configure>',lambda e:draw(e.width))
    def draw(width):
        header.delete('all')
        header.create_image(width//2,74,image=art)
    win.update_idletasks()
    win.geometry('+%d+%d'%(max(0,(win.winfo_screenwidth()-win.winfo_width())//2),
                            max(0,(win.winfo_screenheight()-win.winfo_height())//2)))
    win.mainloop()
    return state['finished']

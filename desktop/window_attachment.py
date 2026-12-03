"""Attach our own windows using public Win32 window metadata; never read chat UI."""
import ctypes
from ctypes import wintypes as wt
from pathlib import PureWindowsPath
import os
import time
import tkinter as tk
from tkinter import font as tkfont

BAR_HEIGHT=48
BAR_COLORS={'surface':'#242424','border':'#3a3a3a','text':'#eeeeee','muted':'#c2c2c2',
            'hover':'#353535','track':'#505050','running':'#9ecbff','done':'#a4d6ac',
            'waiting':'#f0ca86','failed':'#ffb3b8'}

def is_codex_executable(path):
    parts=PureWindowsPath(path).parts
    return (len(parts)>2 and parts[-1].lower() in {'chatgpt.exe','codex.exe'}
            and parts[-2].lower()=='app'
            and any(p.lower().startswith('openai.codex_') for p in parts[:-2]))


def placement(host,work,bar_height=BAR_HEIGHT):
    """Keep one continuous anchor below the titlebar; clamp only to screen bounds."""
    left,top,right,bottom=host;wl,wt,wr,wb=work
    width=min(640,max(320,right-left-240),wr-wl-16)
    x=max(wl+8,min((left+right-width)//2,wr-width-8))
    y=max(wt+4,min(top+36,wb-bar_height-8))
    panel_width=min(480,wr-wl-16)
    # Keep the bar anchored even when an expanded panel has to open upward.
    below=wb-y-bar_height-12
    if below>=350:
        panel_height=min(700,below);py=y+bar_height+4
    else:
        panel_height=min(700,max(350,y-wt-12),wb-wt-16)
        py=max(wt+8,y-panel_height-4)
    px=max(wl+8,min(x+width-panel_width,wr-panel_width-8))
    return (x,y,width,bar_height),(px,py,panel_width,panel_height)


class NativeWindows:
    def __init__(self):
        self.u=ctypes.WinDLL('user32',use_last_error=True)
        self.k=ctypes.WinDLL('kernel32',use_last_error=True)
        self.dwm=ctypes.WinDLL('dwmapi')
        self.gdi=ctypes.WinDLL('gdi32',use_last_error=True)
        self.positions={}
        self.capsule_sizes={}
        self.event_hooks=[];self.event_callback=None
        signatures={
            'GetWindowThreadProcessId':([wt.HWND,ctypes.POINTER(wt.DWORD)],wt.DWORD),
            'GetForegroundWindow':([],wt.HWND),'GetAncestor':([wt.HWND,wt.UINT],wt.HWND),
            'GetWindow':([wt.HWND,wt.UINT],wt.HWND),'GetWindowRect':([wt.HWND,ctypes.POINTER(wt.RECT)],wt.BOOL),
            'IsWindow':([wt.HWND],wt.BOOL),'IsWindowVisible':([wt.HWND],wt.BOOL),'IsIconic':([wt.HWND],wt.BOOL),
            'GetClassNameW':([wt.HWND,wt.LPWSTR,ctypes.c_int],ctypes.c_int),
            'MonitorFromWindow':([wt.HWND,wt.DWORD],wt.HMONITOR),
            'SetWindowPos':([wt.HWND,wt.HWND,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_int,wt.UINT],wt.BOOL),
            'ShowWindow':([wt.HWND,ctypes.c_int],wt.BOOL),
            'SetWindowRgn':([wt.HWND,wt.HANDLE,wt.BOOL],ctypes.c_int),
        }
        for name,(args,result) in signatures.items():
            fn=getattr(self.u,name);fn.argtypes=args;fn.restype=result
        self.k.OpenProcess.argtypes=[wt.DWORD,wt.BOOL,wt.DWORD];self.k.OpenProcess.restype=wt.HANDLE
        self.k.QueryFullProcessImageNameW.argtypes=[wt.HANDLE,wt.DWORD,wt.LPWSTR,ctypes.POINTER(wt.DWORD)]
        self.k.CloseHandle.argtypes=[wt.HANDLE]
        self.gdi.CreateRoundRectRgn.argtypes=[ctypes.c_int]*6;self.gdi.CreateRoundRectRgn.restype=wt.HANDLE
        self.gdi.DeleteObject.argtypes=[wt.HANDLE];self.gdi.DeleteObject.restype=wt.BOOL
        self.callback_type=ctypes.WINFUNCTYPE(wt.BOOL,wt.HWND,wt.LPARAM)
        self.u.EnumWindows.argtypes=[self.callback_type,wt.LPARAM]
        self.dwm.DwmGetWindowAttribute.argtypes=[wt.HWND,wt.DWORD,ctypes.c_void_p,wt.DWORD]
        self.event_type=ctypes.WINFUNCTYPE(None,wt.HANDLE,wt.DWORD,wt.HWND,wt.LONG,wt.LONG,wt.DWORD,wt.DWORD)
        self.u.SetWinEventHook.argtypes=[wt.DWORD,wt.DWORD,wt.HMODULE,self.event_type,wt.DWORD,wt.DWORD,wt.DWORD]
        self.u.SetWinEventHook.restype=wt.HANDLE
        self.u.UnhookWinEvent.argtypes=[wt.HANDLE];self.u.UnhookWinEvent.restype=wt.BOOL

    def watch(self,target,notify):
        self.unwatch();hwnd,pid=target
        def received(hook,event,window,object_id,child_id,thread_id,timestamp):
            # Filter before touching Tk. Own toolbar moves cannot recurse here.
            if event==0x0003 or (window==hwnd and object_id==0 and child_id==0):notify()
        self.event_callback=self.event_type(received)
        try:
            for first,last,process in [(0x800B,0x800B,pid),(0x8001,0x8003,pid),
                                       (0x0016,0x0017,pid),(0x8017,0x8018,pid),(0x0003,0x0003,0)]:
                hook=self.u.SetWinEventHook(first,last,None,self.event_callback,process,0,0)
                if not hook:raise ctypes.WinError(ctypes.get_last_error())
                self.event_hooks.append(hook)
        except OSError:
            self.unwatch();raise

    def unwatch(self):
        # Hooks and callbacks live on the Tk thread and are released before exit.
        for hook in self.event_hooks:self.u.UnhookWinEvent(hook)
        self.event_hooks.clear();self.event_callback=None

    def pid(self,hwnd):
        pid=wt.DWORD();self.u.GetWindowThreadProcessId(hwnd,ctypes.byref(pid));return pid.value

    def path(self,pid):
        handle=self.k.OpenProcess(0x1000,False,pid)
        if not handle:return ''
        try:
            buffer=ctypes.create_unicode_buffer(32768);size=wt.DWORD(len(buffer))
            return buffer.value if self.k.QueryFullProcessImageNameW(handle,0,buffer,ctypes.byref(size)) else ''
        finally:self.k.CloseHandle(handle)

    def discover(self):
        candidates=[];paths={}
        def visit(hwnd,_):
            if not self.u.IsWindowVisible(hwnd) or self.u.GetWindow(hwnd,4):return True
            cls=ctypes.create_unicode_buffer(128);self.u.GetClassNameW(hwnd,cls,len(cls))
            if cls.value!='Chrome_WidgetWin_1':return True
            pid=self.pid(hwnd)
            if pid not in paths:paths[pid]=self.path(pid)
            if is_codex_executable(paths[pid]):candidates.append((hwnd,pid))
            return True
        self.u.EnumWindows(self.callback_type(visit),0)
        foreground=self.u.GetForegroundWindow()
        chosen=next((c for c in candidates if c[0]==foreground),None)
        return chosen or (candidates[0] if len(candidates)==1 else None),len(candidates)

    def valid(self,target):
        return bool(target and self.u.IsWindow(target[0]) and self.pid(target[0])==target[1])

    def available(self,hwnd):
        cloaked=wt.DWORD()
        self.dwm.DwmGetWindowAttribute(hwnd,14,ctypes.byref(cloaked),ctypes.sizeof(cloaked))
        return bool(self.u.IsWindowVisible(hwnd) and not self.u.IsIconic(hwnd) and not cloaked.value)

    def foreground_matches(self,hwnd):
        foreground=self.u.GetForegroundWindow()
        return bool(foreground and (self.u.GetAncestor(foreground,3)==hwnd or self.pid(foreground)==os.getpid()))

    def bounds(self,hwnd):
        rect=wt.RECT()
        if not self.u.GetWindowRect(hwnd,ctypes.byref(rect)):raise OSError('无法读取窗口位置')
        class MonitorInfo(ctypes.Structure):
            _fields_=[('size',wt.DWORD),('monitor',wt.RECT),('work',wt.RECT),('flags',wt.DWORD)]
        info=MonitorInfo();info.size=ctypes.sizeof(info)
        self.u.GetMonitorInfoW.argtypes=[wt.HMONITOR,ctypes.POINTER(MonitorInfo)]
        if not self.u.GetMonitorInfoW(self.u.MonitorFromWindow(hwnd,2),ctypes.byref(info)):raise OSError('无法读取屏幕范围')
        return tuple(getattr(rect,p) for p in ('left','top','right','bottom')),tuple(getattr(info.work,p) for p in ('left','top','right','bottom'))

    def handle(self,window):
        return self.u.GetAncestor(window.winfo_id(),2)

    def expose_toolbar(self,window):
        # A captionless toolbar still needs its own taskbar entry and Alt+F4.
        get_style=self.u.GetWindowLongPtrW;set_style=self.u.SetWindowLongPtrW
        get_style.argtypes=[wt.HWND,ctypes.c_int];get_style.restype=ctypes.c_ssize_t
        set_style.argtypes=[wt.HWND,ctypes.c_int,ctypes.c_ssize_t];set_style.restype=ctypes.c_ssize_t
        hwnd=self.handle(window)
        set_style(hwnd,-20,(get_style(hwnd,-20)&~0x80)|0x40000)
        set_style(hwnd,-8,0)
        self.capsule_sizes[hwnd]=None

    def show(self,window,visible,geometry=None):
        hwnd=self.handle(window)
        if geometry and self.positions.get(hwnd)!=geometry:
            # Only move our own window; NOACTIVATE keeps typing focus in Codex.
            x,y,width,height=geometry
            if not self.u.SetWindowPos(hwnd,-1,x,y,width,height,0x0010|0x0200):raise ctypes.WinError(ctypes.get_last_error())
            self.positions[hwnd]=geometry
        if geometry and hwnd in self.capsule_sizes and self.capsule_sizes[hwnd]!=geometry[2:]:
            width,height=geometry[2:]
            region=self.gdi.CreateRoundRectRgn(0,0,width+1,height+1,height,height)
            if not region:raise ctypes.WinError(ctypes.get_last_error())
            if not self.u.SetWindowRgn(hwnd,region,True):
                self.gdi.DeleteObject(region)
                raise OSError('无法应用工具条圆角')
            # Windows owns a successfully assigned region and frees it later.
            self.capsule_sizes[hwnd]=(width,height)
        if bool(self.u.IsWindowVisible(hwnd))!=visible:
            self.u.ShowWindow(hwnd,4 if visible else 0)


class Attachment:
    def __init__(self,app,api=None):
        self.app=app;self.api=api or NativeWindows();self.target=None
        self.colors=app.palette
        self.expanded=False;self.job=None;self.next_scan=0;self.mode=None;self.closed=False
        self.event_job=None;self.window_dirty=False;self.watched_target=None;self.refreshing=False
        self.bar=tk.Toplevel(app);self.bar.title('需求助手 · 顶部工具条')
        self.bar.protocol('WM_DELETE_WINDOW',app.close)
        self.bar.withdraw();self.bar.overrideredirect(True)
        self.bar.configure(bg=BAR_COLORS['border']);self.bar.geometry(f'640x{BAR_HEIGHT}')
        surface=tk.Frame(self.bar,bg=BAR_COLORS['surface'],padx=8,pady=5)
        surface.pack(fill='both',expand=True,padx=1,pady=1)
        self.controls=tk.Frame(surface,bg=BAR_COLORS['surface']);self.controls.pack(side='right',fill='y')
        self.expand_button=self.button(self.controls,'展开',self.toggle,width=5);self.expand_button.pack(side='left')
        self.detach_button=self.button(self.controls,'独立',self.detach,width=4);self.detach_button.pack(side='left')
        self.exit=self.button(self.controls,'关闭',app.close,width=4);self.exit.pack(side='left')
        tk.Frame(surface,bg=BAR_COLORS['border'],width=1).pack(side='right',fill='y',padx=8,pady=6)
        self.info=tk.Frame(surface,bg=BAR_COLORS['surface']);self.info.pack(side='left',fill='both',expand=True)
        progress=tk.Frame(self.info,bg=BAR_COLORS['surface'],width=56);progress.pack(side='left',fill='y',padx=(2,10))
        progress.pack_propagate(False)
        self.status=tk.Label(progress,text='',font=('Microsoft YaHei UI',9),bg=BAR_COLORS['surface'],fg=BAR_COLORS['muted'],pady=0)
        self.status.pack(fill='x',pady=(2,2))
        self.line=tk.Canvas(progress,height=2,bg=BAR_COLORS['track'],highlightthickness=0);self.line.pack(fill='x')
        self.action=self.button(self.info,'',lambda:app.chat_menu(self.action),width=1,anchor='w',font=('Microsoft YaHei UI',10))
        self.action.pack(side='left',fill='both',expand=True)
        self.action.bind('<Configure>',lambda event:self.render())
        self.line.bind('<Configure>',lambda event:self.render())
        self.bar.bind('<Escape>',lambda event:self.collapse())
        self.bar.update_idletasks()
        self.api.expose_toolbar(self.bar)
        self.render();self.tick();self.pump_events()

    def button(self,parent,text,command,**options):
        defaults=dict(font=('Microsoft YaHei UI',9),padx=3,pady=4,anchor='center')
        defaults.update(options)
        button=tk.Button(parent,text=text,command=command,relief='flat',borderwidth=0,
            bg=BAR_COLORS['surface'],fg=BAR_COLORS['text'],activebackground=BAR_COLORS['hover'],
            activeforeground=BAR_COLORS['text'],highlightthickness=1,highlightbackground=BAR_COLORS['surface'],
            highlightcolor=BAR_COLORS['running'],takefocus=True,cursor='hand2',**defaults)
        button.bind('<Enter>',lambda event:button.configure(bg=BAR_COLORS['hover']))
        button.bind('<Leave>',lambda event:button.configure(bg=BAR_COLORS['surface']))
        button.bind('<Return>',lambda event:button.invoke())
        return button

    def render(self):
        stages=self.app.progress.get('stages',[]);done=sum(s['status']=='done' for s in stages)
        status=self.app.status.cget('text')
        state='failed' if status in {'读取异常','遇到问题'} else 'waiting' if status in {'等待补充','等待整理新消息'} else 'done' if status=='已完成' else 'running'
        short_status={'读取异常':'异常','遇到问题':'异常','等待补充':'待补充','等待整理新消息':'待整理',
                      '等待整理结果':'待整理','已完成':'完成'}.get(status,f'{done}/{len(stages)}' if stages else '等待')
        self.status.configure(text=short_status,fg=BAR_COLORS[state])
        question=self.app.board.get('question') and self.app.copy_button.cget('state')=='normal'
        self.expand_button.configure(text='收起' if self.expanded else '待答 1' if question else '展开')
        value=self.app.task.cget('text')
        width=max(1,self.action.winfo_width()-12);font=tkfont.Font(font=self.action.cget('font'))
        short=value
        while short and font.measure(short+('…' if short!=value else '')+' ▾')>width:short=short[:-1]
        self.action.configure(text=short+('…' if short!=value else '')+' ▾')
        self.line.delete('all');width=self.line.winfo_width();total=max(1,len(stages))
        for i in range(total):
            state=stages[i]['status'] if stages else 'pending'
            fill=BAR_COLORS.get(state,BAR_COLORS['track'])
            if status in {'等待整理新消息','等待整理结果','读取异常'}:fill=BAR_COLORS['track']
            self.line.create_rectangle(i*width/total,0,(i+1)*width/total-2,3,fill=fill,outline='')

    def configure_attached(self):
        if self.mode=='attached':return
        self.mode='attached';self.app.withdraw();self.app.overrideredirect(True)
        self.app.title('需求助手')
        self.app.minsize(320,350)
        self.app.pin_button.pack_forget()
        self.app.dock_button.configure(text='独立',command=self.detach)
        self.app.attach_button.configure(text='收起',command=self.collapse)

    def fallback(self,multiple=False,error=False):
        self.api.show(self.bar,False)
        if self.mode=='fallback':return
        self.mode='fallback';self.app.overrideredirect(False);self.app.minsize(390,580)
        self.app.title('需求助手 · '+('贴附暂不可用' if error else '请激活要贴附的 Codex 窗口' if multiple else '等待 Codex 窗口'))
        self.app.dock_button.configure(text='靠右',command=self.app.dock)
        self.app.attach_button.configure(text='重试',command=self.retry)
        self.app.dock();self.app.deiconify()

    def retry(self):
        self.next_scan=0;self.target=None;self.mode=None
        self.refresh()

    def window_changed(self):
        # A WinEvent callback can arrive inside Tcl's message pump. Calling Tk
        # there re-enters Tcl/GIL handling; communicate only through this flag.
        self.window_dirty=True

    def pump_events(self):
        self.event_job=None
        if self.closed:return
        if self.window_dirty:
            self.window_dirty=False;self.refresh()
        # This wakeup reads one boolean. Window queries run only after an event.
        self.event_job=self.app.after(8,self.pump_events)

    def tick(self):
        self.job=None
        self.refresh()
        if not self.closed:self.job=self.app.after(1000,self.tick)

    def refresh(self):
        if self.closed or self.refreshing:return
        self.refreshing=True
        try:
            if not self.api.valid(self.target):
                self.target=None
                if self.watched_target:
                    self.api.unwatch();self.watched_target=None
                self.api.show(self.bar,False)
                if self.mode=='attached':self.api.show(self.app,False)
                if time.monotonic()>=self.next_scan:
                    self.target,count=self.api.discover();self.next_scan=time.monotonic()+2
                    if not self.target:self.fallback(count>1)
            if self.target:
                if self.target!=self.watched_target:
                    self.api.watch(self.target,self.window_changed);self.watched_target=self.target
                self.configure_attached();hwnd=self.target[0]
                visible=self.api.available(hwnd) and self.api.foreground_matches(hwnd)
                if visible:
                    bar,panel=placement(*self.api.bounds(hwnd))
                    self.api.show(self.bar,True,bar)
                    self.api.show(self.app,self.expanded,panel if self.expanded else None)
                else:
                    self.api.show(self.bar,False);self.api.show(self.app,False)
        except (OSError,tk.TclError):
            self.api.unwatch();self.watched_target=None;self.target=None;self.fallback(error=True)
        finally:self.refreshing=False

    def toggle(self):
        self.expanded=not self.expanded
        if self.expanded:
            if self.app.board.get('question') and self.app.copy_button.cget('state')=='normal':self.app.change_tab('questions')
            self.app.update_idletasks()
        self.render()
        self.refresh()
        if self.expanded:self.app.focus_force()

    def collapse(self):
        if self.expanded:self.toggle()

    def stop(self):
        self.closed=True
        self.api.unwatch();self.watched_target=None
        if self.event_job:self.app.after_cancel(self.event_job)
        if self.job:self.app.after_cancel(self.job)
        self.bar.destroy()

    def detach(self):
        self.stop();self.app.attachment=None
        self.app.overrideredirect(False);self.app.minsize(390,580);self.app.title('需求助手')
        self.app.dock_button.configure(text='靠右',command=self.app.dock)
        self.app.attach_button.configure(text='贴附',command=self.app.attach)
        self.app.pin_button.pack(side='right')
        self.app.attributes('-topmost',self.app.pinned.get())
        self.app.dock();self.app.deiconify()

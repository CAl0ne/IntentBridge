"""Read host window metadata and subscribe to its movement; no chat UI access."""
import ctypes
from ctypes import wintypes as wt
from pathlib import PureWindowsPath
import os

def is_codex_executable(path):
    parts=PureWindowsPath(path).parts
    return (len(parts)>2 and parts[-1].lower() in {'chatgpt.exe','codex.exe'}
            and parts[-2].lower()=='app'
            and any(p.lower().startswith('openai.codex_') for p in parts[:-2]))


class NativeWindows:
    def __init__(self):
        self.u=ctypes.WinDLL('user32',use_last_error=True)
        self.k=ctypes.WinDLL('kernel32',use_last_error=True)
        self.dwm=ctypes.WinDLL('dwmapi')
        self.positions={}
        self.event_hooks=[];self.event_callback=None
        self.pointer_hook=None;self.pointer_callback=None
        signatures={
            'GetWindowThreadProcessId':([wt.HWND,ctypes.POINTER(wt.DWORD)],wt.DWORD),
            'GetForegroundWindow':([],wt.HWND),'GetAncestor':([wt.HWND,wt.UINT],wt.HWND),
            'SetForegroundWindow':([wt.HWND],wt.BOOL),
            'GetWindow':([wt.HWND,wt.UINT],wt.HWND),'GetWindowRect':([wt.HWND,ctypes.POINTER(wt.RECT)],wt.BOOL),
            'IsWindow':([wt.HWND],wt.BOOL),'IsWindowVisible':([wt.HWND],wt.BOOL),'IsIconic':([wt.HWND],wt.BOOL),
            'GetClassNameW':([wt.HWND,wt.LPWSTR,ctypes.c_int],ctypes.c_int),
            'MonitorFromWindow':([wt.HWND,wt.DWORD],wt.HMONITOR),
            'SetWindowPos':([wt.HWND,wt.HWND,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_int,wt.UINT],wt.BOOL),
            'ShowWindow':([wt.HWND,ctypes.c_int],wt.BOOL),
            'WindowFromPoint':([wt.POINT],wt.HWND),
        }
        for name,(args,result) in signatures.items():
            fn=getattr(self.u,name);fn.argtypes=args;fn.restype=result
        self.k.OpenProcess.argtypes=[wt.DWORD,wt.BOOL,wt.DWORD];self.k.OpenProcess.restype=wt.HANDLE
        self.k.QueryFullProcessImageNameW.argtypes=[wt.HANDLE,wt.DWORD,wt.LPWSTR,ctypes.POINTER(wt.DWORD)]
        self.k.CloseHandle.argtypes=[wt.HANDLE]
        self.k.GetProcessTimes.argtypes=[wt.HANDLE]+[ctypes.POINTER(wt.FILETIME)]*4
        self.callback_type=ctypes.WINFUNCTYPE(wt.BOOL,wt.HWND,wt.LPARAM)
        self.u.EnumWindows.argtypes=[self.callback_type,wt.LPARAM]
        self.dwm.DwmGetWindowAttribute.argtypes=[wt.HWND,wt.DWORD,ctypes.c_void_p,wt.DWORD]
        self.event_type=ctypes.WINFUNCTYPE(None,wt.HANDLE,wt.DWORD,wt.HWND,wt.LONG,wt.LONG,wt.DWORD,wt.DWORD)
        self.u.SetWinEventHook.argtypes=[wt.DWORD,wt.DWORD,wt.HMODULE,self.event_type,wt.DWORD,wt.DWORD,wt.DWORD]
        self.u.SetWinEventHook.restype=wt.HANDLE
        self.u.UnhookWinEvent.argtypes=[wt.HANDLE];self.u.UnhookWinEvent.restype=wt.BOOL
        self.pointer_type=ctypes.WINFUNCTYPE(ctypes.c_ssize_t,ctypes.c_int,wt.WPARAM,wt.LPARAM)
        self.u.SetWindowsHookExW.argtypes=[ctypes.c_int,self.pointer_type,wt.HMODULE,wt.DWORD]
        self.u.SetWindowsHookExW.restype=wt.HANDLE
        self.u.CallNextHookEx.argtypes=[wt.HANDLE,ctypes.c_int,wt.WPARAM,wt.LPARAM]
        self.u.CallNextHookEx.restype=ctypes.c_ssize_t
        self.u.UnhookWindowsHookEx.argtypes=[wt.HANDLE];self.u.UnhookWindowsHookEx.restype=wt.BOOL
        self.k.GetModuleHandleW.argtypes=[wt.LPCWSTR];self.k.GetModuleHandleW.restype=wt.HMODULE

    def watch_click(self,notify):
        if self.pointer_hook:return
        class MouseEvent(ctypes.Structure):
            _fields_=[('point',wt.POINT),('data',wt.DWORD),('flags',wt.DWORD),('time',wt.DWORD),('extra',ctypes.c_size_t)]
        def received(code,message,data):
            # Observe only button-down coordinates; never consume input or record other activity.
            if code>=0 and message in (0x0201,0x0204,0x0207):
                try:
                    point=ctypes.cast(data,ctypes.POINTER(MouseEvent)).contents.point
                    notify(point.x,point.y)
                except Exception:pass
            return self.u.CallNextHookEx(self.pointer_hook,code,message,data)
        self.pointer_callback=self.pointer_type(received)
        self.pointer_hook=self.u.SetWindowsHookExW(14,self.pointer_callback,self.k.GetModuleHandleW(None),0)
        if not self.pointer_hook:
            self.pointer_callback=None;raise ctypes.WinError(ctypes.get_last_error())

    def unwatch_click(self):
        if self.pointer_hook:self.u.UnhookWindowsHookEx(self.pointer_hook)
        self.pointer_hook=None;self.pointer_callback=None

    def owned_popup_at(self,point,owner):
        window=self.u.WindowFromPoint(wt.POINT(*point))
        return bool(window and window!=owner and self.u.GetAncestor(window,3)==owner)

    def watch(self,target,notify):
        self.unwatch();hwnd,pid=target
        def received(hook,event,window,object_id,child_id,thread_id,timestamp):
            # Filter before notifying the UI. Own toolbar moves cannot recurse here.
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
        # Hooks and callbacks live on the UI thread and are released before exit.
        for hook in self.event_hooks:self.u.UnhookWinEvent(hook)
        self.event_hooks.clear();self.event_callback=None

    def pid(self,hwnd):
        pid=wt.DWORD();self.u.GetWindowThreadProcessId(hwnd,ctypes.byref(pid));return pid.value

    def cursor(self):
        point=wt.POINT()
        if not self.u.GetCursorPos(ctypes.byref(point)):raise OSError('无法读取指针位置')
        return point.x,point.y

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
        self.window_pids = {pid for _,pid in candidates}
        foreground=self.u.GetForegroundWindow()
        chosen=next((c for c in candidates if c[0]==foreground),None)
        return chosen or (candidates[0] if len(candidates)==1 else None),len(candidates)

    def route_process(self):
        target, _ = self.discover()
        pid = target[1] if target else next(iter(self.window_pids), None) if len(self.window_pids) == 1 else None
        handle = self.k.OpenProcess(0x1000, False, pid) if pid else None
        if not handle:
            return None
        try:
            timestamps = [wt.FILETIME() for _ in range(4)]
            if self.k.GetProcessTimes(handle, *(ctypes.byref(t) for t in timestamps)):
                created = timestamps[0]
                ticks = (created.dwHighDateTime << 32) | created.dwLowDateTime
                return pid, ticks / 10000000 - 11644473600
        finally:
            self.k.CloseHandle(handle)

    def valid(self,target):
        return bool(target and self.u.IsWindow(target[0]) and self.pid(target[0])==target[1])

    def available(self,hwnd):
        cloaked=wt.DWORD()
        self.dwm.DwmGetWindowAttribute(hwnd,14,ctypes.byref(cloaked),ctypes.sizeof(cloaked))
        return bool(self.u.IsWindowVisible(hwnd) and not self.u.IsIconic(hwnd) and not cloaked.value)

    def foreground_matches(self,hwnd):
        foreground=self.u.GetForegroundWindow()
        return bool(foreground and (self.u.GetAncestor(foreground,3)==hwnd or self.pid(foreground)==os.getpid()))

    def activate_host(self,hwnd):
        if self.u.IsIconic(hwnd):
            self.u.ShowWindow(hwnd,9)  # SW_RESTORE
        self.u.SetForegroundWindow(hwnd)

    def bounds(self,hwnd):
        rect=wt.RECT()
        if not self.u.GetWindowRect(hwnd,ctypes.byref(rect)):raise OSError('无法读取窗口位置')
        class MonitorInfo(ctypes.Structure):
            _fields_=[('size',wt.DWORD),('monitor',wt.RECT),('work',wt.RECT),('flags',wt.DWORD)]
        info=MonitorInfo();info.size=ctypes.sizeof(info)
        self.u.GetMonitorInfoW.argtypes=[wt.HMONITOR,ctypes.POINTER(MonitorInfo)]
        if not self.u.GetMonitorInfoW(self.u.MonitorFromWindow(hwnd,2),ctypes.byref(info)):raise OSError('无法读取屏幕范围')
        return tuple(getattr(rect,p) for p in ('left','top','right','bottom')),tuple(getattr(info.work,p) for p in ('left','top','right','bottom'))


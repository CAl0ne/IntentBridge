"""Native integration checks use a dedicated fixture window, never Codex controls."""
import sys
from pathlib import Path
import tempfile
import tkinter as tk
import json
import ctypes
from ctypes import wintypes as wt

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from window_attachment import NativeWindows,Attachment,placement,is_codex_executable
from desktop_app import Companion

assert is_codex_executable(r'C:\Program Files\WindowsApps\OpenAI.Codex_1_x64__publisher\app\ChatGPT.exe')
assert not is_codex_executable(r'C:\Users\A\codex.exe')
assert not is_codex_executable(r'C:\Program Files\WindowsApps\OpenAI.Codex_1_x64__publisher\app\resources\codex.exe')
for host,work in [((100,200,1400,1000),(0,0,1920,1080)),((0,0,1920,1080),(0,0,1920,1040)),((-1920,0,-800,900),(-1920,0,0,1040)),((1800,800,2200,1200),(0,0,1920,1080)),((0,0,500,650),(0,0,800,600))]:
    bar,panel=placement(host,work)
    for x,y,w,h in (bar,panel):
        assert work[0]<=x<x+w<=work[2],(bar,panel)
        assert work[1]<=y<y+h<=work[3],(bar,panel)
    assert bar[1]+bar[3]<=panel[1] or panel[1]+panel[3]<=bar[1]

ys=[placement((100,y,1200,y+700),(0,0,1920,1080))[0][1] for y in range(180)]
assert all(0<=b-a<=1 for a,b in zip(ys,ys[1:])), 'top anchor jumps across a space threshold'

with tempfile.TemporaryDirectory() as folder:
    host=tk.Tk();host.title('贴附测试宿主');host.geometry('900x680+150+180')
    tk.Label(host,text='仅用于检查窗口跟随、最小化和恢复').pack(padx=30,pady=30);host.update()
    native=NativeWindows();target=(native.handle(host),native.pid(native.handle(host)))
    class FixtureWindows(NativeWindows):
        def __init__(self):super().__init__();self.active=True;self.missing=False
        def discover(self):return (None,0) if self.missing else (target,1)
        def foreground_matches(self,hwnd):return self.active
        def valid(self,value):return False if self.missing else super().valid(value)
    session='66666666-6666-4666-8666-666666666666'
    def put(suffix,value):Path(folder,session+suffix).write_text(json.dumps(value,ensure_ascii=False),encoding='utf-8')
    put('.input.json',{'revision':'one','original':'做顶部工具条'})
    put('.intake.json',{'inputRevision':'one','title':'顶部贴附检查','summary':'检查窗口跟随','question':None})
    put('.json',{'status':'running','action':'检查移动、收起和恢复','stages':[{'name':'实现','status':'done'},{'name':'验证','status':'running'}]})
    app=Companion(session,folder);app.update()
    api=FixtureWindows();controller=Attachment(app,api);app.attachment=controller;app.update()
    def step():
        app.after_cancel(controller.job);controller.tick();app.update()
    def visible(widget):return bool(api.u.IsWindowVisible(api.handle(widget)))
    assert visible(controller.bar) and not visible(app)
    assert controller.action.winfo_ismapped(), "toolbar content is not mapped"
    for width in (900,720,560):
        host.geometry(f'{width}x680+150+180');host.update();step()
        assert controller.bar.winfo_height()==48
        assert controller.action.winfo_width()>40,controller.action.winfo_width()
        assert controller.action.winfo_rootx()+controller.action.winfo_width()<controller.controls.winfo_rootx()
        api.u.GetWindowRgn.argtypes=[wt.HWND,wt.HANDLE];api.u.GetWindowRgn.restype=ctypes.c_int
        api.gdi.PtInRegion.argtypes=[wt.HANDLE,ctypes.c_int,ctypes.c_int];api.gdi.PtInRegion.restype=wt.BOOL
        region=api.gdi.CreateRoundRectRgn(0,0,1,1,0,0)
        try:
            assert api.u.GetWindowRgn(api.handle(controller.bar),region)!=0
            assert not api.gdi.PtInRegion(region,0,0), 'toolbar still has square corners'
            assert api.gdi.PtInRegion(region,controller.bar.winfo_width()//2,24)
            assert api.gdi.PtInRegion(region,2,24)
        finally:api.gdi.DeleteObject(region)
        for button in (controller.expand_button,controller.detach_button,controller.exit):
            assert button.winfo_ismapped()
            assert button.winfo_width()>=button.winfo_reqwidth()
            assert button.winfo_rooty()+button.winfo_height()<=controller.bar.winfo_rooty()+48
    host.geometry('900x680+300+240');host.update();step()
    expected,_=placement(*api.bounds(target[0]));actual,_=api.bounds(api.handle(controller.bar))
    assert actual[:2]==expected[:2],(expected,actual)
    controller.toggle();app.update()
    assert visible(app) and controller.expanded
    assert app.canvas.winfo_height()>100
    controller.collapse();app.update();assert not visible(app)
    host.iconify();host.update();step();assert not visible(controller.bar)
    host.deiconify();host.update();step();assert visible(controller.bar)
    api.active=False;step();assert not visible(controller.bar)
    api.active=True;step();assert visible(controller.bar)
    put('.intake.json',{'inputRevision':'one','title':'顶部贴附检查','summary':'检查问题','question':{'text':'请补充错误','why':'定位问题','example':'贴日志'}})
    app.after_cancel(app.job);app.poll();app.update()
    assert controller.expand_button.cget('text')=='待答 1'
    controller.toggle();app.update();assert app.tab=='questions'
    api.missing=True;controller.next_scan=0;step()
    assert controller.mode=='fallback' and visible(app) and not visible(controller.bar)
    step();assert visible(app), 'fallback disappeared between discovery attempts'
    api.missing=False;controller.next_scan=0;step();assert controller.mode=='attached'
    controller.detach();app.update();assert app.attachment is None and visible(app)
    assert not api.event_hooks and controller.event_job is not None
    assert not app.overrideredirect()
    app.close();host.destroy()
print('PASS: executable filter, screen edges, negative monitor coordinates; native fixture move/minimize/restore; background hide; expand/collapse; question sync; missing-host fallback; detach and exit')

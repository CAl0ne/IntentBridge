"""Position only our Qt window; preserve the host's typing focus."""
import ctypes
import time
import math
from PySide6.QtCore import QObject, QTimer, Qt, Signal
from PySide6.QtGui import QRegion
from native_windows import NativeWindows
from chat_data import read_state
from answer_bridge import write


def layout(host,work,dpr,expanded,desired_extent=430,placement=None):
    left,top,right,bottom=host;wl,wt,wr,wb=work
    margin=round(24*dpr);bar_height=round(52*dpr);gap=round(12*dpr)
    bar_width=min(round(640*dpr),max(round(340*dpr),right-left-round(240*dpr)),wr-wl-2*margin)
    bar_left=left+round(placement['x']*dpr) if placement else (left+right-bar_width)//2
    bar_top=top+round(placement['y']*dpr) if placement else top+round(20*dpr)
    x=max(wl,min(bar_left-margin,wr-bar_width-2*margin))
    bar_y=max(wt+round(8*dpr),min(bar_top,wb-bar_height-margin))
    below=wb-bar_y-bar_height-gap-margin;above=bar_y-wt-gap-margin
    panel_above=bool(expanded and below<round(230*dpr) and above>below)
    extent=max(120, min(desired_extent,int((above if panel_above else below)/dpr))) if expanded else desired_extent
    extra=round(extent*dpr)+gap if expanded else 0
    y=bar_y-margin-(extra if panel_above else 0)
    return (x,y,bar_width+2*margin,bar_height+2*margin+extra),extent,panel_above


class Attachment(QObject):
    pointerPressed=Signal(int,int)
    def __init__(self,view,backend,api=None,standalone=False,parent=None):
        super().__init__(parent)
        self.view,self.backend=view,backend
        self.hidden_to_tray=False
        self.api=api or NativeWindows();self.target=None;self.watched=None;self.position=None
        self.drag=None;self.placement_file=backend.folder/'desktop-placement.json'
        try:
            saved=read_state(self.placement_file)
            self.placement=saved if all(isinstance(saved.get(k),(int,float)) and math.isfinite(saved[k]) and abs(saved[k])<100000 for k in ('x','y')) else None
        except (OSError,ValueError):self.placement=None
        self.dirty=True;self.refreshing=False;self.next_scan=0
        self.backend.is_attached=not standalone
        self.pump=QTimer(self);self.pump.setTimerType(Qt.PreciseTimer);self.pump.setInterval(8)
        self.pump.timeout.connect(self.consume);self.pump.start()
        self.maintenance=QTimer(self);self.maintenance.setInterval(1000);self.maintenance.timeout.connect(self.refresh);self.maintenance.start()
        self.pointerPressed.connect(self.pointer_pressed,Qt.QueuedConnection)
        backend.layoutChanged.connect(self.update_click_watch)
        backend.changed.connect(self.update_click_watch)
        backend.attachRequested.connect(self.toggle_attachment)
        backend.moveStarted.connect(self.start_move);backend.moveUpdated.connect(self.move_pointer)
        backend.moveFinished.connect(self.end_move);backend.positionReset.connect(self.reset_position)
        backend.maskChanged.connect(self.update_mask)
        self.view.widthChanged.connect(lambda _:self.update_mask())
        self.view.heightChanged.connect(lambda _:self.update_mask())
        self.view.screenChanged.connect(lambda _:self.mark_dirty())
        self.view.visibleChanged.connect(lambda _:self.update_click_watch())
        self.refresh();self.update_mask();self.update_click_watch()

    def update_click_watch(self):
        if self.view.isVisible() and (self.backend.opened or self.backend.noticeActive):
            try:self.api.watch_click(self.pointerPressed.emit)
            except OSError:self.set_notice('外部点击收起暂不可用，可点击收起')
        else:self.api.unwatch_click()

    @staticmethod
    def inside_shape(item,x,y):
        x-=item.x();y-=item.y();width=item.width();height=item.height()
        if not 0<=x<=width or not 0<=y<=height:return False
        radius=min(float(item.property('radius') or 0),width/2,height/2)
        near_x=max(radius,min(x,width-radius));near_y=max(radius,min(y,height-radius))
        return (x-near_x)**2+(y-near_y)**2<=radius**2

    def pointer_pressed(self,x,y):
        if self.drag or not (self.backend.opened or self.backend.noticeActive):return
        try:
            hwnd=int(self.view.winId());bounds,_=self.api.bounds(hwnd);dpr=self.view.devicePixelRatio()
            local_x,local_y=(x-bounds[0])/dpr,(y-bounds[1])/dpr
            root=self.view.rootObject();capsule=root.findChild(QObject,'capsule')
            if self.inside_shape(capsule,local_x,local_y):return
            if self.api.owned_popup_at((x,y),hwnd):return
            self.backend.collapse()
        except OSError:pass

    def update_mask(self):
        root=self.view.rootObject()
        if root:
            width=min(self.view.width(),round(root.property('visibleWidth') or self.view.width()))
            top=round(root.property('visibleTop'))
            height=round(root.property('visibleHeight'))
            self.view.setMask(QRegion((self.view.width()-width)//2,top,width,height))

    def mark_dirty(self):self.dirty=True

    def start_move(self,local_x=None,local_y=None):
        try:
            bounds,_=self.api.bounds(int(self.view.winId()))
            # Use the press event, not a cursor that may already be at the end of a fast drag.
            dpr=self.view.devicePixelRatio()
            origin=self.api.cursor() if local_x is None else (round(bounds[0]+local_x*dpr),round(bounds[1]+local_y*dpr))
            self.drag=(origin,bounds)
        except OSError:self.drag=None

    def move_pointer(self):
        if not self.drag:return
        try:
            pointer,bounds=self.drag;cursor=self.api.cursor()
            x=bounds[0]+cursor[0]-pointer[0];y=bounds[1]+cursor[1]-pointer[1]
            self.show_at((x,y,bounds[2]-bounds[0],bounds[3]-bounds[1]),True)
        except OSError:self.end_move()

    def end_move(self):
        if not self.drag:return
        self.drag=None
        if self.backend.is_attached and self.api.valid(self.target):
            try:
                own,_=self.api.bounds(int(self.view.winId()));host,_=self.api.bounds(self.target[0])
                dpr=self.view.devicePixelRatio();root=self.view.rootObject()
                bar_y=root.property('panelExtent')+36 if root.property('panelAbove') else 24
                self.placement={'x':(own[0]+24*dpr-host[0])/dpr,'y':(own[1]+bar_y*dpr-host[1])/dpr}
                write(self.placement_file,self.placement)
            except OSError:self.set_notice('位置已调整，暂未保存')
        self.refresh()

    def reset_position(self):
        self.drag=None;self.placement=None;self.position=None
        try:write(self.placement_file,{})
        except OSError:self.set_notice('本次已复位，暂未保存')
        self.refresh()

    def consume(self):
        if self.dirty:self.dirty=False;self.refresh()

    def set_notice(self,text):
        if self.backend.notice!=text:self.backend.notice=text;self.backend.changed.emit()

    def toggle_attachment(self):
        self.backend.is_attached=not self.backend.is_attached
        self.backend.changed.emit();self.position=None
        if not self.backend.is_attached:self.api.unwatch();self.watched=None;self.target=None
        self.refresh()

    def show_at(self,geometry,visible):
        hwnd=int(self.view.winId())
        if geometry and geometry!=self.position:
            if not self.api.u.SetWindowPos(hwnd,-1,*geometry,0x0010|0x0200):raise ctypes.WinError(ctypes.get_last_error())
            self.position=geometry
        if self.view.isVisible()!=visible:
            if visible:self.view.show()
            else:self.view.hide()

    def standalone(self,notice=''):
        self.set_notice(notice)
        screen=self.view.screen();area=screen.availableGeometry()
        width=min(688,area.width()-24)
        extent=min(430,area.height()-150)
        root=self.view.rootObject();root.setProperty('panelAbove',False);root.setProperty('panelExtent',extent)
        # Keep the native rendering surface stable across clicks. The mask exposes just the visible part.
        height=100+extent+12
        if not self.view.isVisible() or self.position is None:
            self.view.setGeometry(area.right()-width-12,area.top()+12,width,height)
        else:self.view.resize(width,height)
        self.position=(self.view.x(),self.view.y(),width,height)
        self.view.show()

    def hide_to_tray(self):
        self.hidden_to_tray=True
        self.drag=None
        self.backend.collapse()
        self.view.hide()
        self.pump.stop()
        self.maintenance.stop()
        self.api.unwatch()
        self.watched=None

    def restore_from_tray(self):
        self.hidden_to_tray=False
        self.next_scan=0
        self.position=None
        self.backend.poll()
        self.pump.start()
        self.maintenance.start()
        if self.backend.is_attached:
            if not self.api.valid(self.target):
                self.target,_=self.api.discover()
            if self.target:
                self.api.activate_host(self.target[0])
        self.refresh()

    def refresh(self):
        if self.hidden_to_tray or self.refreshing or self.drag:return
        self.refreshing=True
        try:
            if not self.backend.is_attached:
                self.standalone();return
            if not self.api.valid(self.target):
                self.target=None
                if self.watched:self.api.unwatch();self.watched=None
                if time.monotonic()>=self.next_scan:
                    self.target,count=self.api.discover();self.next_scan=time.monotonic()+2
                    if not self.target:self.standalone('请激活要贴附的 Codex 窗口' if count>1 else '等待 Codex 窗口 · 可先浏览对话');return
                if not self.target:return
            if self.target!=self.watched:
                self.api.watch(self.target,self.mark_dirty);self.watched=self.target
            self.set_notice('')
            visible=self.api.available(self.target[0]) and self.api.foreground_matches(self.target[0])
            if visible:
                geometry,extent,above=layout(*self.api.bounds(self.target[0]),self.view.devicePixelRatio(),True,placement=self.placement)
                root=self.view.rootObject();root.setProperty('panelExtent',extent);root.setProperty('panelAbove',above)
                self.show_at(geometry,True)
            else:self.show_at(None,False)
        except OSError:self.api.unwatch();self.target=None;self.watched=None;self.standalone('贴附暂不可用 · 可使用独立窗口')
        finally:self.refreshing=False

    def stop(self):
        self.pump.stop();self.maintenance.stop();self.api.unwatch();self.api.unwatch_click()

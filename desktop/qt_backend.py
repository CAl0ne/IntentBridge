"""Qt presentation state. Selection changes never participate in message routing."""
import ctypes
import json
import sys
from pathlib import Path

from PySide6.QtCore import QObject, Property, Signal, Slot, QTimer, QFileSystemWatcher
from PySide6.QtGui import QGuiApplication
from chat_data import ChatCatalog, session_id, read_state, pending, delivery_label, compose
if not getattr(sys,'frozen',False):
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'plugins/codex-task-intake/hooks'))
import answer_bridge


def load_snapshot(folder, session):
    incoming,board,progress,delivery=[read_state(folder/(session+suffix)) for suffix in
                                    ('.input.json','.intake.json','.json','.delivery.json')]
    for data,keys in [(incoming,['original','revision','updatedAt']),
                      (board,['title','summary','executionPrompt','inputRevision','draftId','teaching','updatedAt']),
                      (progress,['title','action','blocker','status','updatedAt']),
                      (delivery,['draftId','inputRevision','status','detail'])]:
        if any(not isinstance(data.get(key,''),str) for key in keys):raise ValueError('Invalid text')
    for key in ('facts','assumptions','acceptance','needs'):
        if not isinstance(board.get(key,[]),list) or any(not isinstance(v,str) for v in board.get(key,[])):
            raise ValueError('Invalid list')
    question=board.get('question')
    if question and (not isinstance(question,dict) or any(not isinstance(question.get(key,''),str) for key in ('text','why','example'))):
        raise ValueError('Invalid question')
    stages=progress.get('stages',[])
    if not isinstance(stages,list) or any(not isinstance(s,dict) or not isinstance(s.get('name'),str) or s.get('status') not in {'pending','running','waiting','done','failed'} for s in stages):
        raise ValueError('Invalid stages')
    if delivery and delivery.get('status') not in {'prepared','sent','received','failed','uncertain'}:
        raise ValueError('Invalid receipt')
    return incoming,board,progress,delivery


class Backend(QObject):
    changed=Signal()
    layoutChanged=Signal()
    hideRequested=Signal()
    attachRequested=Signal()
    moveStarted=Signal(float,float)
    moveUpdated=Signal()
    moveFinished=Signal()
    positionReset=Signal()
    maskChanged=Signal()

    def __init__(self,folder,session=None,parent=None,active_route=None,activity=None):
        super().__init__(parent)
        self.folder=Path(folder);self.folder.mkdir(parents=True,exist_ok=True)
        self.preferences=self.folder/'desktop-view.json'
        try:config=read_state(self.preferences)
        except (OSError,ValueError):config={}
        chosen=session or config.get('session')
        try:self.session=session_id(chosen) if chosen else None
        except (ValueError,TypeError,AttributeError):self.session=None
        self.follow=config.get('followActiveChat',True) is not False
        self.active_route=active_route
        self.activity=activity
        self.last_route=None
        self.catalog=ChatCatalog(self.folder);self.cache={}
        self.rows=[];self.current={};self.opened=False;self.page='list';self.is_attached=True;self.notice=''
        self.alert={};self.event_keys=None
        self.alert_timer=QTimer(self);self.alert_timer.setSingleShot(True);self.alert_timer.setInterval(6000)
        self.alert_timer.timeout.connect(self.dismissNotice)
        self.motion=True
        try:
            enabled=ctypes.c_int(1)
            if ctypes.windll.user32.SystemParametersInfoW(0x1042,0,ctypes.byref(enabled),0):self.motion=bool(enabled.value)
        except AttributeError:pass
        self.watcher=QFileSystemWatcher([str(self.folder)],self)
        self.debounce=QTimer(self);self.debounce.setSingleShot(True);self.debounce.setInterval(60)
        self.debounce.timeout.connect(self.poll)
        self.watcher.directoryChanged.connect(lambda _:self.debounce.start())
        self.timer=QTimer(self);self.timer.setInterval(1000);self.timer.timeout.connect(self.poll);self.timer.start()
        self.route_timer=QTimer(self);self.route_timer.setInterval(200)
        self.route_timer.timeout.connect(self.refresh_route)
        if self.active_route:self.route_timer.start()
        self.poll()

    @Property('QVariantList',notify=changed)
    def chats(self):return self.rows

    @Property('QVariantMap',notify=changed)
    def detail(self):return self.current

    @Property(bool,notify=changed)
    def followLatest(self):return self.follow

    @Property(bool,notify=layoutChanged)
    def expanded(self):return self.opened

    @Property(str,notify=layoutChanged)
    def currentPage(self):return self.page

    @Property(bool,notify=changed)
    def attached(self):return self.is_attached

    @Property(str,notify=changed)
    def connectionNotice(self):return self.notice

    @Property(bool,constant=True)
    def motionEnabled(self):return self.motion

    @Property(int,notify=changed)
    def pendingQuestions(self):
        if self.follow:return int(bool(self.current.get('questionId')))
        return sum(bool(row.get('questionId')) for row in self.rows)

    @Property('QVariantMap',notify=changed)
    def islandNotice(self):return self.alert

    @Property(bool,notify=changed)
    def noticeActive(self):return bool(self.alert)

    @staticmethod
    def event_key(row):
        revision=row.get('inputRevision','')
        if row.get('questionId'):
            return ('question',row['questionId'])
        if row.get('stale'):return None
        if row.get('error') or row.get('state')=='failed':return ('blocked',revision,row.get('action',''))
        if row.get('blocker') or row.get('needs'):
            return ('blocked',revision,row.get('blocker') or '\n'.join(row['needs']))
        if row.get('state')=='done':return ('done',revision)
        return None

    def check_notices(self,rows):
        keys={row['session']:self.event_key(row) for row in rows}
        # Seed existing states on startup, so historical completions do not replay.
        changes=[] if self.event_keys is None else [row for row in rows if keys[row['session']] and keys[row['session']]!=self.event_keys.get(row['session'])]
        self.event_keys=keys
        if self.alert and keys.get(self.alert['session'])!=self.alert.get('key'):
            self.dismissNotice()
        if self.follow:changes=[row for row in changes if row['session']==self.session]
        if self.opened or not changes:return
        row=next((row for row in changes if row['session']==self.session),changes[0])
        kind=keys[row['session']][0]
        self.alert={'session':row['session'],'title':row['title'],'kind':kind,'state':row['state'],'key':keys[row['session']],
                    'heading':{'question':'请在 Codex 回答','blocked':'遇到卡点','done':'任务已完成'}[kind],
                    'message':row['question'].get('text','') if kind=='question' else row['blocker'] or row['action'],
                    'count':row['count'],'fraction':row['fraction']}
        self.alert_timer.start();self.changed.emit()

    @Slot()
    def dismissNotice(self):
        self.alert_timer.stop()
        if self.alert:self.alert={};self.changed.emit()

    @Slot()
    def openNotice(self):
        session=self.alert.get('session')
        self.dismissNotice()
        if session and self.follow:self.showDetails()
        elif session:self.selectChat(session)
        else:self.toggleExpanded()

    @Slot()
    def updateMask(self):self.maskChanged.emit()

    def snapshot(self,session):
        old=self.cache.get(session,{})
        try:
            files=[self.folder/(session+s) for s in ('.input.json','.intake.json','.json','.delivery.json')]
            signature=tuple((p.stat().st_mtime_ns,p.stat().st_size) if p.exists() else None for p in files)
            if old.get('signature')==signature:return old['value'],old.get('error',False)
            value=load_snapshot(self.folder,session)
            self.cache[session]={'signature':signature,'value':value,'error':False}
            return value,False
        except (OSError,ValueError,TypeError,KeyError):
            # The fallback belongs to this UUID, never to the previously selected chat.
            return old.get('value',({},{},{},{})),True

    def describe(self,session):
        (incoming,board,progress,delivery),error=self.snapshot(session)
        stale=pending(incoming,board)
        if (stale or 'inputRevision' in progress) and progress.get('inputRevision')!=incoming.get('revision'):progress={}
        stages=progress.get('stages',[]);total=len(stages);done=sum(s['status']=='done' for s in stages)
        question=board.get('question') if not stale else None
        state='failed' if error else 'pending' if stale else 'waiting' if question or board.get('needs') else progress.get('status','pending')
        if state not in {'done','waiting','failed','running','pending'}:state='pending'
        status='读取异常' if error else '已收到，等待引导' if stale else '等待在 Codex 回答' if question else '等待补充材料' if board.get('needs') else {'done':'已完成','waiting':'执行受阻' if progress.get('blocker') else '等待继续','failed':'遇到问题','running':'进行中'}.get(state,'等待整理')
        title=board.get('title') or progress.get('title') or ' '.join(incoming.get('original','').split())[:28] or '等待整理的对话'
        action='当前聊天状态暂不可读，等待恢复。' if error else '已收到你的原话，等待 Codex 判断是否需要补充。' if stale else progress.get('action') or board.get('summary') or '在 Codex 继续交流即可。'
        capsule_status='异常' if error else '已收到' if stale else '待答' if question else '待补充' if board.get('needs') else {'waiting':'受阻' if progress.get('blocker') else '待继续','failed':'异常','done':'完成'}.get(state,'')
        live=self.activity.read(session,incoming) if self.activity and self.session==session and incoming and not error else {}
        if not error:
            if live.get('question'):
                question={'text':live['question']}
                state,status,capsule_status,action='waiting','等待在 Codex 回答','待答',live['action']
            elif not question and not (board.get('needs') and not stale):
                if progress:
                    state=progress.get('status','pending')
                    status={'running':'进行中','done':'已完成','waiting':'执行受阻' if progress.get('blocker') else '等待继续','failed':'遇到问题'}.get(state,'待开始')
                    capsule_status={'running':'进行中','done':'完成','waiting':'受阻' if progress.get('blocker') else '待继续','failed':'异常'}.get(state,'待开始')
                    action=progress.get('action') or status
                if live and (not progress or (state in ('pending','running') and live['state'] in ('ended','stopped'))):
                    state={'running':'running','ended':'ended','stopped':'stopped'}[live['state']]
                    status=capsule_status={'running':'进行中','ended':'本轮结束','stopped':'已中断'}[state]
                    action=live['action']
        question_id=answer_bridge.question_id(session,incoming.get('revision',''),question) if question and not error else ''
        timing={};timing_text=[]
        if not stale:
            raw=board.get('timing',{})
            if isinstance(raw,dict):timing['firstGuidanceMs']=answer_bridge.elapsed_ms(raw.get('receivedAt'),raw.get('firstGuidanceAt'))
            for key,label in [('firstGuidanceMs','首次引导')]:
                value=timing.get(key)
                if value is not None:timing_text.append(f'{label} {value/1000:.2f} 秒')
        return {'session':session,'title':title,'shortId':session[:8],'status':status,'state':state,'inputRevision':incoming.get('revision',''),
                'count':f'{done}/{total}' if total else '—','fraction':done/total if total else 0,
                'selected':session==self.session,'action':action,'error':error,'stale':stale,
                'flow':'读取异常' if error else delivery_label(incoming,board,delivery),
                'summary':board.get('summary',''),'prompt':board.get('executionPrompt',''),
                'original':incoming.get('original',''),'question':question or {},'needs':board.get('needs',[]) if not stale else [],
                'questionId':question_id,
                'capsuleStatus':capsule_status,'timing':timing,'timingText':' · '.join(timing_text),
                'facts':board.get('facts',[]),'acceptance':board.get('acceptance',[]),'assumptions':board.get('assumptions',[]),
                'stages':stages,'liveNote':live.get('action',''),'blocker':progress.get('blocker',''),'canCopy':bool(board) and not stale and not error,
                'updatedAt':max(incoming.get('updatedAt',''),board.get('updatedAt',''),progress.get('updatedAt',''))}

    def refresh_route(self):
        if self.follow and self.active_route:
            route=self.active_route()
            if route!=self.last_route:self.poll(route)

    @Slot()
    def poll(self,route=None):
        try:entries=self.catalog.refresh()
        except OSError:
            self.notice='暂时无法读取聊天目录';self.changed.emit();return
        previous=self.session
        if self.follow:
            route=route if route is not None else self.active_route() if self.active_route else (False,None)
            if route!=self.last_route:
                self.last_route=route
                self.session=route[1]
                self.dismissNotice()
        sessions=[item['session'] for item in entries]
        rows=[self.describe(sid) for sid in sessions]
        labels=[(row['title'],row['shortId']) for row in rows]
        for row in rows:
            if labels.count((row['title'],row['shortId']))>1:row['shortId']=row['session']
        current=next((row for row in rows if row['session']==self.session),{})
        if not current:
            known=bool(self.last_route and self.last_route[0])
            title='此对话暂无需求记录' if self.session else '当前页面暂无需求记录' if known else '等待识别当前对话'
            current={'session':self.session or '', 'title':title, 'empty':True, 'canCopy':False}
        if rows!=self.rows or current!=self.current or previous!=self.session:
            self.rows,self.current=rows,current;self.changed.emit()
        self.check_notices(rows)
        if previous!=self.session:self.save()

    def save(self):
        try:
            temporary=self.preferences.with_suffix('.tmp')
            temporary.write_text(json.dumps({'session':self.session,'followActiveChat':self.follow}),encoding='utf-8')
            temporary.replace(self.preferences)
        except OSError:self.notice='本次选择已生效，暂未保存';self.changed.emit()

    @Slot()
    def collapse(self):
        self.dismissNotice()
        if self.opened:
            self.opened=False;self.layoutChanged.emit()
            if self.follow and self.last_route and self.session!=self.last_route[1]:
                self.last_route=None;self.poll()

    @Slot()
    def toggleExpanded(self):
        if self.opened:
            self.collapse();return
        self.dismissNotice()
        self.opened=True;self.page='details' if self.follow else 'list'
        self.layoutChanged.emit()

    @Slot()
    def showList(self):
        self.dismissNotice()
        self.opened=True;self.page='list';self.layoutChanged.emit()

    @Slot()
    def showDetails(self):
        self.opened=True;self.page='details';self.layoutChanged.emit()

    @Slot(str)
    def selectChat(self,session):
        session=session_id(session)
        if not any(row['session']==session for row in self.rows):return
        self.dismissNotice()
        self.session=session;self.page='details';self.opened=True
        self.poll()
        self.save();self.changed.emit();self.layoutChanged.emit()

    @Slot(bool)
    def setFollow(self,value):
        self.follow=value;self.last_route=None;self.poll();self.save();self.changed.emit()

    @Slot()
    def copyDraft(self):
        self.poll()
        if self.current.get('canCopy'):
            snapshot,_=self.snapshot(self.session)
            QGuiApplication.clipboard().setText(compose(snapshot[1]))

    @Slot()
    def toggleAttachment(self):self.attachRequested.emit()

    @Slot(float,float)
    def startMove(self,x,y):self.moveStarted.emit(x,y)

    @Slot()
    def movePointer(self):self.moveUpdated.emit()

    @Slot()
    def endMove(self):self.moveFinished.emit()

    @Slot()
    def resetPosition(self):self.positionReset.emit()

    @Slot()
    def hideToTray(self):self.hideRequested.emit()

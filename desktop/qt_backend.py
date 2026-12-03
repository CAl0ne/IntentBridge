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
    quitRequested=Signal()
    attachRequested=Signal()
    moveStarted=Signal(float,float)
    moveUpdated=Signal()
    moveFinished=Signal()
    positionReset=Signal()
    maskChanged=Signal()

    def __init__(self,folder,session=None,parent=None):
        super().__init__(parent)
        self.folder=Path(folder);self.folder.mkdir(parents=True,exist_ok=True)
        self.preferences=self.folder/'desktop-view.json'
        try:config=read_state(self.preferences)
        except (OSError,ValueError):config={}
        chosen=session or config.get('session')
        try:self.session=session_id(chosen) if chosen else None
        except (ValueError,TypeError,AttributeError):self.session=None
        self.follow=config.get('followLatest',True) is not False
        self.catalog=ChatCatalog(self.folder);self.cache={}
        self.rows=[];self.current={};self.opened=False;self.page='list';self.is_attached=True;self.notice=''
        self.answer_error='';self.editing_question=None
        self.alert={};self.event_keys=None
        self.alert_timer=QTimer(self);self.alert_timer.setSingleShot(True);self.alert_timer.setInterval(6000)
        self.alert_timer.timeout.connect(self.dismissNotice)
        self.seen_path=self.folder/'desktop-question-seen.json'
        try:self.seen=read_state(self.seen_path)
        except (OSError,ValueError):self.seen={}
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
    def pendingQuestions(self):return sum(bool(row.get('questionId')) and row.get('answer',{}).get('status') not in {'sent','received'} for row in self.rows)

    @Property(str,notify=changed)
    def answerError(self):return self.answer_error

    @Property('QVariantMap',notify=changed)
    def islandNotice(self):return self.alert

    @Property(bool,notify=changed)
    def noticeActive(self):return bool(self.alert)

    @staticmethod
    def event_key(row):
        if row.get('stale'):return None
        revision=row.get('inputRevision','')
        if row.get('questionId') and row.get('answer',{}).get('status')=='draft':
            return ('question',row['questionId'])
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
        if self.opened or not changes:return
        row=next((row for row in changes if row['session']==self.session),changes[0])
        kind=keys[row['session']][0]
        self.alert={'session':row['session'],'title':row['title'],'kind':kind,'state':row['state'],
                    'heading':{'question':'需要你回答','blocked':'遇到卡点','done':'任务已完成'}[kind],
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
        if session:self.selectChat(session)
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
        stages=progress.get('stages',[]);total=len(stages);done=sum(s['status']=='done' for s in stages)
        question=board.get('question') if not stale else None
        state='failed' if error else 'waiting' if stale or question or board.get('needs') else progress.get('status','pending')
        if state not in {'done','waiting','failed','running','pending'}:state='pending'
        status='读取异常' if error else '待整理新消息' if stale else '等待补充' if question or board.get('needs') else {'done':'已完成','waiting':'等待补充','failed':'遇到问题','running':'进行中'}.get(state,'等待整理')
        title=board.get('title') or progress.get('title') or '等待整理的对话'
        action='当前聊天状态暂不可读，等待恢复。' if error else '收到新消息，等待 Codex 整理。' if stale else progress.get('action') or board.get('summary') or '在 Codex 继续交流即可。'
        question_id='';answer={}
        if question and not error:
            try:
                question_id=answer_bridge.current_question(self.folder,session)['questionId']
                answer=answer_bridge.display(self.folder,session,question_id)
            except (OSError,ValueError):answer={'message':'问题或回答记录已变化，请等待更新','editable':False,'connected':False}
        return {'session':session,'title':title,'shortId':session[:8],'status':status,'state':state,'inputRevision':incoming.get('revision',''),
                'count':f'{done}/{total}' if total and not stale else '—','fraction':done/total if total and not stale else 0,
                'selected':session==self.session,'action':action,'error':error,'stale':stale,
                'flow':'读取异常' if error else delivery_label(incoming,board,delivery),
                'summary':board.get('summary',''),'prompt':board.get('executionPrompt',''),
                'original':incoming.get('original',''),'question':question or {},'needs':board.get('needs',[]) if not stale else [],
                'questionId':question_id,'answer':answer,
                'facts':board.get('facts',[]),'acceptance':board.get('acceptance',[]),'assumptions':board.get('assumptions',[]),
                'stages':stages,'blocker':progress.get('blocker',''),'canCopy':bool(board) and not stale and not error,
                'updatedAt':max(incoming.get('updatedAt',''),board.get('updatedAt',''),progress.get('updatedAt',''))}

    @Slot()
    def poll(self):
        try:entries=self.catalog.refresh()
        except OSError:
            self.notice='暂时无法读取聊天目录';self.changed.emit();return
        previous=self.session
        previous_question=self.current.get('questionId')
        editing=self.opened and self.page=='question' and self.editing_question
        if self.follow and not editing and self.catalog.latest():self.session=self.catalog.latest()
        sessions=[item['session'] for item in entries]
        if self.session and self.session not in sessions:sessions.append(self.session)
        rows=[self.describe(sid) for sid in sessions]
        labels=[(row['title'],row['shortId']) for row in rows]
        for row in rows:
            if labels.count((row['title'],row['shortId']))>1:row['shortId']=row['session']
        current=next((row for row in rows if row['session']==self.session),{})
        if rows!=self.rows or current!=self.current or previous!=self.session:
            self.rows,self.current=rows,current;self.changed.emit()
        question_id=current.get('questionId')
        if self.editing_question and question_id!=self.editing_question:self.editing_question=None
        if previous_question and not question_id and self.page=='question' and self.opened:
            self.opened=False;self.page='list';self.layoutChanged.emit()
        self.check_notices(rows)
        if question_id and self.seen.get(self.session)!=question_id:
            self.seen[self.session]=question_id
            try:answer_bridge.write(self.seen_path,self.seen)
            except OSError:pass
            if current.get('answer',{}).get('status')=='draft':
                self.dismissNotice()
                self.opened=True;self.page='question';self.answer_error='';self.layoutChanged.emit()
        if previous!=self.session:self.save()

    def save(self):
        try:
            temporary=self.preferences.with_suffix('.tmp')
            temporary.write_text(json.dumps({'session':self.session,'followLatest':self.follow}),encoding='utf-8')
            temporary.replace(self.preferences)
        except OSError:self.notice='本次选择已生效，暂未保存';self.changed.emit()

    @Slot()
    def collapse(self):
        self.dismissNotice()
        if self.opened:
            self.opened=False;self.layoutChanged.emit()

    @Slot()
    def toggleExpanded(self):
        self.dismissNotice()
        self.opened=not self.opened
        if self.opened:self.page='question' if self.current.get('questionId') and self.current.get('answer',{}).get('status') not in {'sent','received'} else 'list'
        self.layoutChanged.emit()

    @Slot()
    def showList(self):
        self.dismissNotice()
        self.opened=True;self.page='list';self.editing_question=None;self.layoutChanged.emit()

    @Slot()
    def showQuestion(self):
        if self.current.get('questionId'):
            self.opened=True;self.page='question';self.answer_error='';self.layoutChanged.emit()

    @Slot()
    def showDetails(self):
        self.opened=True;self.page='details';self.layoutChanged.emit()

    @Slot(str,str,str)
    def saveAnswer(self,session,question,text):
        try:
            answer_bridge.save(self.folder,session,question,text);self.answer_error=''
            self.editing_question=question if text else None
        except (OSError,ValueError) as error:self.answer_error=str(error)
        self.poll();self.changed.emit()

    @Slot(str,str,str)
    def submitAnswer(self,session,question,text):
        try:
            answer_bridge.save(self.folder,session,question,text)
            answer_bridge.submit(self.folder,session,question,text);self.answer_error=''
        except (OSError,ValueError) as error:self.answer_error=str(error)
        self.poll();self.changed.emit()

    @Slot(str)
    def selectChat(self,session):
        session=session_id(session)
        if not any(row['session']==session for row in self.rows):return
        self.dismissNotice()
        self.session=session;self.follow=False;self.page='details';self.opened=True
        self.poll()
        if self.current.get('questionId'):self.page='question'
        self.answer_error='';self.save();self.changed.emit();self.layoutChanged.emit()

    @Slot(bool)
    def setFollow(self,value):
        self.follow=value;self.editing_question=None;self.poll();self.save();self.changed.emit()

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
    def quit(self):self.quitRequested.emit()

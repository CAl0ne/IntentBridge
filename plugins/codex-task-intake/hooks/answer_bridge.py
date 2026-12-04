"""Question-bound local answers. Only the waiting Codex sends through the host tool."""
import argparse
from contextlib import contextmanager
import hashlib
import json
import math
from pathlib import Path
import re
import secrets
import time
import uuid

ROOT=Path(__file__).resolve().parent/'progress-data'
STATES={'draft','queued','prepared','sent','received','resumed','failed','uncertain'}


def elapsed_ms(start,end):
    if any(isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) for v in (start,end)) or end<start:
        return None
    return round((end-start)*1000,1)


def question_id(session,revision,question):
    return hashlib.sha256(json.dumps([session,revision,question],ensure_ascii=False,sort_keys=True).encode('utf-8')).hexdigest()


def read(path):
    if not path.exists():return {}
    if path.stat().st_size>200000:raise ValueError('状态文件过大')
    value=json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(value,dict):raise ValueError('状态格式无效')
    return value


def write(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_name(path.name+'.'+secrets.token_hex(5)+'.tmp')
    try:
        temporary.write_text(json.dumps(value,ensure_ascii=False),encoding='utf-8')
        temporary.replace(path)
    finally:temporary.unlink(missing_ok=True)


def path(root,session,suffix):
    if not isinstance(session,str) or str(uuid.UUID(session))!=session:raise ValueError('聊天标识无效')
    return Path(root)/(session+suffix)


def answer_path(root,session,question):
    if not isinstance(question,str) or not re.fullmatch('[a-f0-9]{64}',question):raise ValueError('问题标识无效')
    return path(root,session,'.'+question+'.answer.json')


@contextmanager
def locked(file):
    lock=file.with_suffix('.lock')
    # Kernel locks are released even if a waiting Codex process is interrupted.
    import msvcrt
    with lock.open('a+b') as handle:
        if handle.tell()==0:handle.write(b'0');handle.flush()
        handle.seek(0)
        try:msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:raise ValueError('正在处理这条回答，请稍后再试') from None
        try:yield
        finally:handle.seek(0);msvcrt.locking(handle.fileno(),msvcrt.LK_UNLCK,1)


def current_question(root,session,expected=None):
    incoming=read(path(root,session,'.input.json'));board=read(path(root,session,'.intake.json'))
    revision=incoming.get('revision');question=board.get('question')
    if not revision or board.get('inputRevision')!=revision or not isinstance(question,dict) or not question.get('text'):
        raise ValueError('问题已更新或已解决，请查看最新问题')
    if any(not isinstance(question.get(key,''),str) for key in ('text','why','example')):raise ValueError('问题格式无效')
    identity=question_id(session,revision,question)
    if expected and expected!=identity:raise ValueError('问题已更新，旧回答不能发送')
    return {'session':session,'questionId':identity,'inputRevision':revision,'question':question,'title':board.get('title','')}


def record(root,session,question):
    value=read(answer_path(root,session,question))
    if value and (value.get('session')!=session or value.get('questionId')!=question or value.get('status') not in STATES
                  or not isinstance(value.get('text'),str) or len(value['text'])>12000):raise ValueError('回答记录无效')
    return value


def listening(root,session,question):
    lease=read(path(root,session,'.answer-listener.json'))
    return lease.get('questionId')==question and isinstance(lease.get('expires'),(int,float)) and lease['expires']>time.time()


def display(root,session,question):
    value=record(root,session,question);active=listening(root,session,question)
    status=value.get('status','draft')
    message={'queued':'回答已提交，等待 Codex 同步','prepared':'正在同步到原聊天','sent':'已发送，等待原聊天接收','received':'原聊天已收到，等待继续执行','resumed':'Codex 已依据回答继续执行',
             'failed':'发送失败，回答已保留，请在原聊天继续','uncertain':'发送结果待核对，回答已保留'}.get(status)
    if status=='queued' and not active:message='已提交到本地，等待原聊天接通；若聊天已结束，请在原聊天发“继续”。'
    return {'text':value.get('text',''),'status':status,'editable':status=='draft','connected':active,
            'timing':{key:elapsed_ms(value.get('submittedAt'),value.get(field)) for key,field in
                      [('answerReceivedMs','receivedAt'),('answerResumedMs','resumedAt')]},
            'message':message or ('填写后发送到提出问题的聊天' if active else '回答通道未连接；可以先提交到本地，接通后才会发送。聊天已结束时请在原聊天发“继续”。')}


def save(root,session,question,text):
    if not isinstance(text,str) or len(text)>12000:raise ValueError('回答最多 12000 字')
    file=answer_path(root,session,question)
    with locked(file):
        current=current_question(root,session,question);previous=record(root,session,question)
        if previous.get('status','draft')!='draft':raise ValueError('回答已提交，不能重复修改或发送')
        write(file,{**current,'text':text,'status':'draft','updatedAt':time.time()})


def submit(root,session,question,text):
    if not isinstance(text,str) or not text.strip() or len(text)>12000:raise ValueError('请先填写回答，最多 12000 字')
    file=answer_path(root,session,question)
    with locked(file):
        current=current_question(root,session,question);previous=record(root,session,question)
        if previous.get('status','draft')!='draft':raise ValueError('这条回答已提交，不能重复发送')
        # Explicit submission can wait locally across listener gaps; it is never a send receipt.
        identity=hashlib.sha256(json.dumps([question,text],ensure_ascii=False).encode('utf-8')).hexdigest()
        now=time.time()
        write(file,{**current,'text':text,'answerId':identity,'status':'queued','submittedAt':now,'updatedAt':now})
        return identity


def wait(root,session,question=None,timeout=55,prepare_answer=False):
    if not 0<=timeout<=55:raise ValueError('等待时长必须在 0 到 55 秒之间')
    current=current_question(root,session,question);question=current['questionId']
    lease=path(root,session,'.answer-listener.json');token=secrets.token_hex(16)
    with locked(lease):
        end=time.monotonic()+timeout;heartbeat=0
        try:
            while True:
                current_question(root,session,question)
                if time.monotonic()>=heartbeat:
                    write(lease,{'questionId':question,'listenerId':token,'expires':time.time()+3})
                    heartbeat=time.monotonic()+1
                value=record(root,session,question)
                if value.get('status')=='queued':
                    if prepare_answer:return {'status':'prepared',**prepare(root,session,question)}
                    return {'status':'queued',**current,'answerId':value['answerId'],'answer':value['text']}
                if value.get('status') not in (None,'draft'):return {'status':value['status'],**current}
                if time.monotonic()>=end:return {'status':'waiting',**current}
                time.sleep(0.2)
        finally:
            if read(lease).get('listenerId')==token:lease.unlink(missing_ok=True)


def prepare(root,session,question):
    file=answer_path(root,session,question)
    with locked(file):
        current_question(root,session,question);value=record(root,session,question)
        if value.get('status')!='queued':raise ValueError('没有待发送回答，或已经尝试发送；不要重试')
        identity=hashlib.sha256(json.dumps([question,value['text']],ensure_ascii=False).encode('utf-8')).hexdigest()
        if value.get('answerId')!=identity:raise ValueError('回答内容已变化，停止发送')
        prompt=('【用户补充回答｜需求助手】\n回答编号：'+identity+'\n问题编号：'+question+
                '\n用户在需求助手中填写并点击发送，目标为提出问题的本聊天。\n\n问题：'+value['question']['text']+
                '\n\n用户回答（原文）：\n'+value['text']+
                '\n\n请将此回答与原始需求一起理解并继续；不要再次转发本条消息。用户随后在 Codex 的新补充优先。')
        now=time.time()
        value.update(status='prepared',prompt=prompt,preparedAt=now,updatedAt=now);write(file,value)
        return {'threadId':session,'questionId':question,'answerId':identity,'prompt':prompt}


def receipt(root,session,question,answer,status):
    file=answer_path(root,session,question)
    with locked(file):
        value=record(root,session,question)
        if not answer or value.get('answerId')!=answer:raise ValueError('回答版本不匹配')
        if status not in {'sent','received','resumed','failed','uncertain'}:raise ValueError('Invalid receipt status')
        # A late receipt remains historical; it cannot claim execution for superseded input.
        if status=='resumed':
            incoming=read(path(root,session,'.input.json'));board=read(path(root,session,'.intake.json'))
            if incoming.get('revision')!=value.get('inputRevision') or board.get('inputRevision')!=value.get('inputRevision'):
                raise ValueError('问题已更新，不能标记旧回答为继续执行')
            if board.get('question') and question_id(session,board['inputRevision'],board['question'])!=question:
                raise ValueError('问题已更新，不能标记旧回答为继续执行')
        allowed={'prepared':{'sent','received','resumed','failed','uncertain'},'sent':{'received','resumed'},
                 'received':{'resumed'},'uncertain':{'sent','received','resumed','failed'}}
        if status!=value['status'] and status not in allowed.get(value['status'],set()):raise ValueError('回执状态转换无效')
        now=time.time()
        if status in {'sent','received','resumed'}:value.setdefault(status+'At',now)
        if status=='resumed':value.setdefault('receivedAt',now)
        value.update(status=status,updatedAt=now);write(file,value)
        return {'status':status,'answerId':answer}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command',choices=['info','wait','prepare','receipt'])
    parser.add_argument('--session',required=True);parser.add_argument('--question');parser.add_argument('--answer')
    parser.add_argument('--status',choices=['sent','received','resumed','failed','uncertain'])
    parser.add_argument('--prepare',action='store_true',help='Validate and reserve a submitted answer before returning from wait; does not send it')
    parser.add_argument('--timeout',type=float,default=55);parser.add_argument('--data-dir',type=Path,default=ROOT)
    args=parser.parse_args()
    try:
        if args.command=='info':result=current_question(args.data_dir,args.session,args.question)
        elif args.command=='wait':result=wait(args.data_dir,args.session,args.question,args.timeout,args.prepare)
        elif args.command=='prepare':result=prepare(args.data_dir,args.session,args.question)
        else:result=receipt(args.data_dir,args.session,args.question,args.answer,args.status)
    except (OSError,ValueError) as error:result={'status':'unavailable','detail':str(error)}
    print(json.dumps(result,ensure_ascii=True))

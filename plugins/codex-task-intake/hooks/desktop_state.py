"""Publish drafts and track explicit delivery through the current Codex chat."""
import argparse
import datetime
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import secrets
import sys
import time
from contextlib import contextmanager
from xml.etree import ElementTree

SESSION = re.compile(r'[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}\Z')
ROOT = Path(__file__).resolve().parent / 'progress-data'
PROMPT_SECTIONS = ('角色', '环境', '背景', '目标', '范围', '约束', '输入与参考', '工作步骤', '输出格式', '验收标准')


def validate_markdown_sections(prompt):
    """Check the selected section headings on new drafts. Preserve the original text."""
    previous = -1
    has_content = False
    fence = ''
    for line in prompt.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if fence:
            if re.fullmatch(re.escape(fence[0]) + '{' + str(len(fence)) + ',}', stripped):
                fence = ''
            else:
                has_content = True
            continue
        heading = re.fullmatch(r' {0,3}(#{1,6})(?:[ \t]+(.*?)|)[ \t]*', line)
        if heading:
            name = (heading[2] or '').strip()
            if heading[1] != '##' or name not in PROMPT_SECTIONS:
                raise ValueError('请使用约定的二级栏目标题：' + '、'.join(PROMPT_SECTIONS))
            index = PROMPT_SECTIONS.index(name)
            if index <= previous:
                raise ValueError('栏目重复或次序错误：' + name)
            if previous >= 0 and not has_content:
                raise ValueError('栏目缺少正文：' + PROMPT_SECTIONS[previous])
            previous, has_content = index, False
            continue
        if previous < 0:
            raise ValueError('提示词正文必须从标准栏目标题开始')
        opening = re.match(r' {0,3}(`{3,}|~{3,})', line)
        if opening:
            fence = opening[1]
        else:
            has_content = True
    if fence or previous < 0 or not has_content:
        raise ValueError('请补齐栏目正文和代码围栏')


def session_path(root, session, suffix):
    if not isinstance(session, str) or not SESSION.fullmatch(session):
        raise ValueError('Invalid session UUID')
    return Path(root) / (session.lower() + suffix)


def stamp():
    return datetime.datetime.now().astimezone().isoformat(timespec='seconds')


def atomic_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + '.' + secrets.token_hex(5) + '.tmp')
    try:
        temp.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
        os.replace(temp, path)
    finally:
        if temp.exists():
            temp.unlink()


def capture_input(root, session, prompt):
    if not isinstance(prompt, str) or not prompt.strip():
        return
    # Keep only the latest message for this chat; raw user text stays data, not instructions.
    revision = hashlib.sha256(prompt.encode('utf-8')).hexdigest() + '-' + secrets.token_hex(4)
    atomic_write(session_path(root, session, '.input.json'), {
        'original': prompt[:16000], 'truncated': len(prompt) > 16000,
        'revision': revision, 'updatedAt': stamp(), 'receivedAt':time.time(),
    })


def text_field(value, name, maximum, required=False):
    if not isinstance(value, str) or len(value) > maximum or (required and not value.strip()):
        raise ValueError('Invalid ' + name)
    return value


def string_list(data, key, maximum=12):
    items = data.get(key, [])
    if not isinstance(items, list) or len(items) > maximum:
        raise ValueError('Invalid ' + key)
    return [text_field(item, key, 1200, True) for item in items]


def validate(data):
    if not isinstance(data, dict):
        raise ValueError('Expected an object')
    clean = {
        'title': text_field(data.get('title'), 'title', 160, True),
        'summary': text_field(data.get('summary'), 'summary', 4000, True),
        'facts': string_list(data, 'facts'),
        'assumptions': string_list(data, 'assumptions', 6),
        'acceptance': string_list(data, 'acceptance'),
        'needs': string_list(data, 'needs', 8),
        'teaching': text_field(data.get('teaching', ''), 'teaching', 500),
        'executionPrompt': text_field(data.get('executionPrompt', ''), 'executionPrompt', 12000),
        'question': None,
    }
    if 'executionFormat' in data:
        kind = data['executionFormat']
        if kind not in ('markdown', 'xml'):
            raise ValueError('Invalid executionFormat; use markdown or xml')
        # Omitted fields stay omitted so existing drafts keep their content hash.
        clean['executionFormat'] = kind
        prompt = clean['executionPrompt']
        if kind == 'xml' and prompt.strip():
            if re.search(r'<!\s*(?:DOCTYPE|ENTITY)\b', prompt, re.IGNORECASE):
                raise ValueError('XML must not contain DTD or entity declarations')
            try:
                ElementTree.fromstring(prompt)
            except ElementTree.ParseError as error:
                raise ValueError('Invalid XML executionPrompt: ' + str(error)) from None
    question = data.get('question')
    if question is not None:
        if not isinstance(question, dict):
            raise ValueError('Expected one question object or null')
        clean['question'] = {
            'text': text_field(question.get('text'), 'question.text', 800, True),
            'why': text_field(question.get('why'), 'question.why', 800, True),
            'example': text_field(question.get('example', ''), 'question.example', 1200),
        }
    return clean


def draft_id(data, revision):
    content = {k: v for k, v in validate(data).items() if k != 'teaching'}
    raw = json.dumps([revision, content], ensure_ascii=False, sort_keys=True).encode('utf-8')
    return hashlib.sha256(raw).hexdigest()


def answers_module():
    spec=importlib.util.spec_from_file_location('intake_answers',Path(__file__).resolve().with_name('answer_bridge.py'))
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module


def update(root, session, data):
    clean = validate(data)
    prompt = clean['executionPrompt']
    if prompt.strip() and clean.get('executionFormat', 'markdown') == 'markdown':
        validate_markdown_sections(prompt)
    input_path = session_path(root, session, '.input.json')
    # The caller must bind its interpretation to the input it actually reviewed.
    current = json.loads(input_path.read_text(encoding='utf-8')) if input_path.exists() else {}
    expected = data.get('inputRevision', '')
    if expected != current.get('revision', ''):
        raise ValueError('New input arrived; review it before publishing this interpretation')
    board_path = session_path(root, session, '.intake.json')
    try:
        previous=json.loads(board_path.read_text(encoding='utf-8')) if board_path.exists() else {}
        if not isinstance(previous,dict) or previous.get('inputRevision')!=expected:previous={}
    except (OSError,ValueError):previous={}
    bridge=answers_module()
    old_timing=previous.get('timing',{})
    if not isinstance(old_timing,dict):old_timing={}
    received=current.get('receivedAt')
    timing={'receivedAt':received} if bridge.elapsed_ms(received,time.time()) is not None else {}
    for field in ('firstGuidanceAt','firstQuestionAt'):
        if bridge.elapsed_ms(received,old_timing.get(field)) is not None:timing[field]=old_timing[field]
    now=time.time()
    if clean['question'] or clean['needs'] or clean['executionPrompt'].strip():timing.setdefault('firstGuidanceAt',now)
    if clean['question']:timing.setdefault('firstQuestionAt',now)
    last_question=bridge.question_id(session,expected,clean['question']) if clean['question'] else previous.get('lastQuestionId','')
    clean.update(inputRevision=expected, updatedAt=stamp(), draftId=draft_id(clean, expected),
                 executionState='clarifying' if clean['question'] or clean['needs'] else 'ready' if clean['executionPrompt'].strip() else 'draft')
    clean.update(timing=timing,lastQuestionId=last_question)
    atomic_write(board_path, clean)
    return clean


def metrics(root,session):
    current_path=session_path(root,session,'.input.json');board_path=session_path(root,session,'.intake.json')
    bridge=answers_module();incoming=bridge.read(current_path);board=bridge.read(board_path)
    result={'inputRevision':incoming.get('revision','')}
    if not incoming or board.get('inputRevision')!=incoming.get('revision'):return result
    timing=board.get('timing',{})
    if isinstance(timing,dict):
        for name,field in [('firstGuidanceMs','firstGuidanceAt'),('firstQuestionMs','firstQuestionAt')]:
            value=bridge.elapsed_ms(timing.get('receivedAt'),timing.get(field))
            if value is not None:result[name]=value
    qid=board.get('lastQuestionId')
    if qid:
        answer=bridge.record(root,session,qid)
        if answer.get('inputRevision')==incoming.get('revision'):
            for name,field in [('answerReceivedMs','receivedAt'),('answerResumedMs','resumedAt')]:
                value=bridge.elapsed_ms(answer.get('submittedAt'),answer.get(field))
                if value is not None:result[name]=value
    return result


def checked_draft(root, session, expected_draft):
    board_path = session_path(root, session, '.intake.json')
    input_path = session_path(root, session, '.input.json')
    if not board_path.exists() or not input_path.exists():
        raise ValueError('A current input and intake draft are required')
    if board_path.stat().st_size > 200000 or input_path.stat().st_size > 100000:
        raise ValueError('State exceeds limit')
    board = json.loads(board_path.read_text(encoding='utf-8'))
    current = json.loads(input_path.read_text(encoding='utf-8'))
    revision = current.get('revision')
    if not revision or board.get('inputRevision') != revision:
        raise ValueError('New input arrived; review it and publish a new draft')
    clean = validate(board)
    if clean['question'] or clean['needs'] or not clean['executionPrompt'].strip():
        raise ValueError('Resolve the open question/material needs and provide an execution prompt first')
    digest = draft_id(clean, revision)
    if not expected_draft or expected_draft != digest or board.get('draftId') != digest:
        raise ValueError('Draft changed; read the latest draft before sending it')
    # Recheck after validation; newer chat input always supersedes this tool output.
    if json.loads(input_path.read_text(encoding='utf-8')).get('revision') != revision:
        raise ValueError('New input arrived while preparing the draft')
    return clean, revision, digest


@contextmanager
def delivery_lock(root, session):
    lock = session_path(root, session, '.delivery.lock')
    Path(root).mkdir(parents=True, exist_ok=True)
    try:
        lock.mkdir()
    except FileExistsError:
        raise ValueError('A delivery operation is already in progress; do not resend') from None
    try:
        yield
    finally:
        lock.rmdir()


def prepare_delivery(root, session, expected_draft):
    """Reserve one send per human input; this function does not send messages."""
    delivery_path = session_path(root, session, '.delivery.json')
    with delivery_lock(root, session):
        clean, revision, digest = checked_draft(root, session, expected_draft)
        if delivery_path.exists():
            previous = json.loads(delivery_path.read_text(encoding='utf-8'))
            if not isinstance(previous, dict):raise ValueError('Invalid delivery record; inspect before retrying')
            if previous.get('inputRevision') == revision:
                raise ValueError('This input already has a delivery attempt; do not resend automatically')
        prompt = ('【需求助手整理稿｜自动转交】\n交接编号：'+digest+
                  '\n此稿由助手根据本聊天的用户原话及补充整理，供用户查看提问方式。\n\n'+clean['executionPrompt']+
                  '\n\n执行说明：这是已整理的转交稿，不再次整理或自动转发。用户后续原话优先；仅在已有授权范围内继续当前任务，不创建新聊天。')
        record = {'status':'prepared', 'inputRevision':revision, 'draftId':digest,
                  'prompt':prompt, 'updatedAt':stamp(), 'detail':'整理稿已准备，尚未调用发送接口。'}
        atomic_write(delivery_path, record)
        return {'status':'prepared', 'threadId':session, 'draftId':digest, 'inputRevision':revision, 'prompt':prompt}


def delivery_receipt(root, session, expected_draft, status, detail='', received_prompt=None):
    if status not in {'sent', 'received', 'failed', 'uncertain'}:
        raise ValueError('Invalid delivery status')
    with delivery_lock(root, session):
        path = session_path(root, session, '.delivery.json')
        data = json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(data, dict) or data.get('draftId') != expected_draft:
            raise ValueError('Delivery changed; do not overwrite a newer attempt')
        if status=='received':
            if not isinstance(received_prompt,str) or received_prompt!=data.get('prompt'):
                raise ValueError('Received message differs from the prepared prompt; do not acknowledge garbled or missing content')
            data['receiptContentVerified']=True
        allowed = {'prepared':{'sent','received','failed','uncertain'}, 'sent':{'received'},
                   'received':set(), 'failed':set(), 'uncertain':{'sent','received','failed'}}
        if status != data.get('status') and status not in allowed.get(data.get('status'), set()):
            raise ValueError('Invalid receipt transition')
        data.update(status=status, detail=text_field(detail, 'detail', 1000), updatedAt=stamp())
        atomic_write(path, data)
    return {'status':status, 'session':session, 'draftId':expected_draft}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['update', 'input', 'prepare', 'receipt', 'metrics'])
    parser.add_argument('--session', required=True)
    parser.add_argument('--file', type=Path)
    parser.add_argument('--draft')
    parser.add_argument('--status', choices=['sent','received','failed','uncertain'])
    parser.add_argument('--detail', default='')
    parser.add_argument('--received-file',type=Path,help='UTF-8 actual received message body; required for received receipt')
    parser.add_argument('--prepare',action='store_true',help='Publish and reserve this draft in one call; does not send it')
    parser.add_argument('--data-dir',type=Path,default=ROOT)
    args = parser.parse_args()
    ROOT=args.data_dir
    if args.command=='metrics':result=metrics(ROOT,args.session)
    elif args.command in {'prepare','receipt'}:
        if not args.draft:parser.error(args.command + ' requires --draft')
        if args.command == 'prepare':result = prepare_delivery(ROOT, args.session, args.draft)
        else:
            if not args.status:parser.error('receipt requires --status')
            received_prompt=None
            if args.status=='received':
                if not args.received_file:parser.error('received receipt requires --received-file containing the actual received body')
                if args.received_file.stat().st_size>200000:raise ValueError('Received message exceeds limit')
                received_prompt=args.received_file.read_text(encoding='utf-8-sig')
            result = delivery_receipt(ROOT, args.session, args.draft, args.status, args.detail, received_prompt)
    else:
        if args.file is None:parser.error(args.command + ' requires --file')
        if args.file.stat().st_size > 100000:
            raise ValueError('Input file exceeds 100 KB')
        data = json.loads(args.file.read_text(encoding='utf-8-sig'))
        result = {'status': 'updated', 'session': args.session}
        if args.command == 'input':
            capture_input(ROOT, args.session, data['prompt'])
        else:
            board = update(ROOT, args.session, data)
            result.update(draftId=board['draftId'], executionState=board['executionState'])
            if board['question']:result['questionId']=board['lastQuestionId']
            if args.prepare:result=prepare_delivery(ROOT,args.session,board['draftId'])
    # ASCII JSON survives Windows code-page conversions; parse it before forwarding prompt.
    sys.stdout.buffer.write((json.dumps(result, ensure_ascii=True)+'\n').encode('ascii'))

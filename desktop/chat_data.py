"""Shared chat state helpers; independent of either UI toolkit."""
import json
from pathlib import Path
import uuid


def session_id(value):
    parsed = str(uuid.UUID(value))
    if parsed != value.lower():
        raise ValueError('聊天标识格式无效')
    return parsed


def read_state(path):
    if not path.exists():
        return {}
    if path.stat().st_size > 200000:
        raise ValueError('状态文件过大')
    value = json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(value, dict):
        raise ValueError('状态格式无效')
    return value


def pending(incoming, board):
    return bool(incoming) and incoming.get('revision') != board.get('inputRevision')


class ChatCatalog:
    """Discover only plugin inputs. Background progress never changes recency."""
    def __init__(self, folder):
        self.folder = Path(folder)
        self.cache = {}
        self.entries = []

    def refresh(self):
        entries, seen = [], set()
        for path in self.folder.glob('*.input.json'):
            try:
                session = session_id(path.name[:-len('.input.json')])
                board_path = self.folder/(session+'.intake.json')
                stat = path.stat()
                board_stat = board_path.stat() if board_path.exists() else None
                signature = (stat.st_mtime_ns, stat.st_size,
                             (board_stat.st_mtime_ns, board_stat.st_size) if board_stat else None)
                cached = self.cache.get(session)
                if not cached or cached[0] != signature:
                    valid, title = False, ''
                    try:
                        incoming = read_state(path)
                        valid = isinstance(incoming.get('revision'),str) and bool(incoming['revision']) and isinstance(incoming.get('original'),str)
                    except (OSError, ValueError, TypeError):pass
                    try:
                        title = read_state(board_path).get('title','')
                        if not isinstance(title,str):title = ''
                    except (OSError, ValueError, TypeError):pass
                    title = ' '.join(title.split())[:28] or '等待整理的聊天'
                    cached = (signature, {'session':session, 'label':title+' · '+session[:8],
                                          'mtime':stat.st_mtime_ns, 'valid':valid})
                    self.cache[session] = cached
                entries.append(cached[1]);seen.add(session)
            except (OSError, ValueError):continue
        self.cache = {key:value for key,value in self.cache.items() if key in seen}
        self.entries = sorted(entries,key=lambda item:(item['mtime'],item['session']),reverse=True)
        return self.entries

    def latest(self):
        return next((item['session'] for item in self.entries if item['valid']),None)


def compose(board):
    if board.get('executionPrompt'):return board['executionPrompt']
    parts = [board.get('summary', '')]
    for key, title in [('facts','已确认要求'),('acceptance','验收标准'),('assumptions','待验证的假设')]:
        if board.get(key):
            parts.append(title+'\n'+'\n'.join('• '+x for x in board[key]))
    return '\n\n'.join(parts)


def delivery_label(incoming, board, delivery):
    if pending(incoming,board):return '新要求待整理'
    if board.get('question') or board.get('needs'):return '正在补问'
    if not board.get('executionPrompt'):return '正在整理' if incoming else '等待原话'
    if delivery.get('draftId')==board.get('draftId') and delivery.get('inputRevision')==board.get('inputRevision'):
        return {'prepared':'整理稿待发送','sent':'整理稿已发送','received':'Codex 已收到整理稿',
                'failed':'整理稿发送失败','uncertain':'发送结果待核对'}.get(delivery.get('status'),'整理稿待发送')
    return '整理稿待发送'



"""Read public-facing activity for the selected, already-submitted Codex message."""
from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sqlite3
import time


class TurnActivity:
    def __init__(self, home):
        self.home = Path(home)
        self.key = None
        self.path = None
        self.retry_at = 0
        self.reset()

    def reset(self):
        self.offset = None
        self.discard = False
        self.matched = False
        self.state = ''
        self.note = ''
        self.question = ''
        self.command_count = 0

    def find_path(self, session):
        # Resolve the selected UUID only, without searching through other conversations.
        for db in sorted(self.home.glob('state_*.sqlite'), reverse=True):
            with closing(sqlite3.connect(db.as_uri() + '?mode=ro', uri=True, timeout=0.05)) as conn:
                row = conn.execute('SELECT rollout_path FROM threads WHERE id=?', (session,)).fetchone()
            if row and isinstance(row[0], str):
                path = Path(row[0].removeprefix('\\\\?\\')).resolve()
                if path.is_relative_to((self.home/'sessions').resolve()) and path.name.endswith('-'+session+'.jsonl'):
                    return path
        return None

    @staticmethod
    def starting_offset(stream, size, cutoff):
        # Timestamps prefix each JSONL row. Seek close to the receipt even in long chats.
        lo, hi = 0, size
        while hi - lo > 262144:
            mid = (lo + hi) // 2
            stream.seek(mid)
            chunk = stream.read(min(131072, hi-mid))
            stamp = re.search(rb'\n\{"timestamp":"([^"]{24})"', chunk)
            if not stamp:
                # The midpoint can fall inside a large attachment.
                hi = mid
            elif stamp[1] < cutoff:
                lo = mid + stamp.start() + 1
            else:
                hi = mid
        return lo

    def consume(self, row, incoming, since):
        payload = row.get('payload')
        if not isinstance(payload, dict):
            return
        kind = payload.get('type')
        is_event = row.get('type') == 'event_msg'
        item = payload.get('item', {}) if is_event and kind=='item_completed' else {}
        if not isinstance(item, dict):
            return
        if item.get('type') == 'UserMessage' or (is_event and kind=='user_message'):
            parts = [c['text'] for c in item.get('content', []) if isinstance(c, dict) and isinstance(c.get('text'), str)]
            message = '\n'.join(parts) if parts else payload.get('message', '')
            if not isinstance(message, str):
                return
            original = incoming['original'].strip()
            stamp = datetime.fromisoformat(row['timestamp'].replace('Z','+00:00')).timestamp()
            matches = message.strip().startswith(original) if incoming.get('truncated') else message.strip() == original
            if original and matches and abs(stamp-since) <= 30:
                self.matched, self.state, self.note, self.question = True, '', '', ''
                self.command_count = 0
            elif self.matched and message.lstrip().startswith('<send_user_message_question_reply>'):
                self.state, self.note, self.question = 'running', '已收到问题卡的回答', ''
            else:
                self.matched, self.state, self.note, self.question = False, '', '', ''
            return
        if not self.matched:
            return
        if is_event and kind == 'task_started':
            self.matched, self.state, self.note, self.question = False, '', '', ''
        elif is_event and kind in ('turn_aborted', 'task_complete'):
            if kind == 'turn_aborted' or not self.question:
                self.state = 'stopped' if kind == 'turn_aborted' else 'ended'
                self.note = '本轮执行已中断' if kind == 'turn_aborted' else 'Codex 已结束本轮回复'
                self.question = ''
        elif item.get('type') == 'AgentMessage' and item.get('questions'):
            titles = [q['title'] for q in item['questions'] if isinstance(q,dict) and isinstance(q.get('title'),str)]
            if titles:
                self.question = '\n'.join(titles)[:1200]
                self.state, self.note = 'waiting', 'Codex 已在原对话发出问题卡'
        elif not self.question:
            if item.get('type') == 'AgentMessage' and item.get('phase') == 'commentary':
                texts = [v['text'] for v in item.get('content',[]) if isinstance(v,dict) and isinstance(v.get('text'),str)]
                self.state = 'running'
                self.note = ' '.join(texts)[:450] or 'Codex 已更新工作说明'
            elif item.get('type') == 'CommandExecution':
                self.state = 'running'
                self.command_count += 1
                parsed = item.get('parsed_cmd') or []
                names = [Path(c['name']).name for c in parsed if isinstance(c,dict) and c.get('type')=='read' and isinstance(c.get('name'),str)]
                result = item.get('exit_code')
                if names and result == 0:
                    self.note = '已读取 ' + '、'.join(names[:3])[:180]
                elif result == 0:
                    self.note = '本轮第 ' + str(self.command_count) + ' 条命令已执行成功'
                elif type(result) is int:
                    self.note = '本轮第 ' + str(self.command_count) + ' 条命令已结束，退出码 ' + str(result)
                else:
                    self.note = '已执行本轮第 ' + str(self.command_count) + ' 条命令'
            elif row.get('type')=='response_item' and kind in ('function_call','custom_tool_call'):
                self.state = 'running'
                if not self.note:
                    self.note = 'Codex 正在调用工具'

    def read(self, session, incoming):
        key = session, incoming.get('revision')
        if key != self.key:
            self.key, self.path, self.retry_at = key, None, 0
            self.reset()
        try:
            since = incoming.get('receivedAt')
            if not isinstance(since,(int,float)):
                since = datetime.fromisoformat(incoming['updatedAt']).timestamp()
            if not self.path and time.monotonic() >= self.retry_at:
                self.retry_at = time.monotonic()+3
                self.path = self.find_path(session)
            if not self.path:
                return {}
            size = self.path.stat().st_size
            if self.offset is not None and size < self.offset:
                self.reset()
            if size != self.offset:
                with self.path.open('rb') as stream:
                    if self.offset is None:
                        cutoff = datetime.fromtimestamp(since-30,timezone.utc).isoformat(timespec='milliseconds').replace('+00:00','Z').encode()
                        self.offset = self.starting_offset(stream, size, cutoff)
                    stream.seek(self.offset)
                    stop = min(size,self.offset + 2*1024*1024)
                    while stream.tell() < stop:
                        line = stream.readline(262144)
                        if not line.endswith(b'\n'):
                            if len(line)<262144:
                                break
                            self.discard = True
                        else:
                            if not self.discard and (b'"type":"event_msg"' in line[:110] or b'"type":"response_item"' in line[:110]):
                                try:
                                    self.consume(json.loads(line), incoming, since)
                                except (ValueError, TypeError, KeyError, AttributeError):
                                    pass
                            self.discard = False
                        self.offset = stream.tell()
                    if stream.tell() < size and self.offset >= stop:
                        return {}
        except (OSError, sqlite3.Error, ValueError, KeyError, OverflowError):
            self.path = None
            self.reset()
            return {}
        return {'state':self.state,'action':self.note,'question':self.question} if self.matched and self.state else {}

"""Local per-chat progress. Update from a JSON file; serve only the panel and state."""
import argparse
import datetime
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import URLError
from urllib.request import urlopen
from urllib.parse import urlsplit

SESSION = re.compile(r'[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}\Z')
STATUSES = {'pending', 'running', 'waiting', 'done', 'failed'}
ROOT = Path(__file__).resolve().parent


def validate(data):
    if not isinstance(data, dict):
        raise ValueError('State must be an object')
    for field in ('title', 'action', 'blocker'):
        if not isinstance(data.get(field), str) or len(data[field]) > 1200:
            raise ValueError(f'{field} must be a string of at most 1200 characters')
    stages = data.get('stages')
    if not isinstance(stages, list) or not 1 <= len(stages) <= 12:
        raise ValueError('Use 1 to 12 real stages')
    clean = []
    for s in stages:
        if not isinstance(s, dict) or not isinstance(s.get('status'), str) or s['status'] not in STATUSES or not isinstance(s.get('name'), str) or not s['name'].strip() or len(s['name']) > 100:
            raise ValueError('Each stage needs a name and valid status')
        stage = {'name': s['name'], 'status': s['status']}
        if 'detail' in s:
            if not isinstance(s['detail'], str) or len(s['detail']) > 1200:
                raise ValueError('Stage detail must be text of at most 1200 characters')
            stage['detail'] = s['detail'].strip()
        clean.append(stage)
    # One current stage; completed stages must form a prefix, so the bar never lies.
    phase = 'done'
    active = 0
    for s in clean:
        if s['status'] == 'done' and phase != 'done':
            raise ValueError('Completed stages must precede unfinished stages')
        if s['status'] != 'done':
            phase = 'unfinished'
        if s['status'] in ('running', 'waiting', 'failed'):
            active += 1
    if active > 1:
        raise ValueError('Only one stage can be current')
    first_open = next((s for s in clean if s['status'] != 'done'), None)
    if active and first_open['status'] == 'pending':
        raise ValueError('The current stage must be the first unfinished stage')
    status = first_open['status'] if first_open else 'done'
    if status == 'waiting' and not data['blocker'].strip():
        raise ValueError('Waiting requires a specific blocker')
    return {k: data[k] for k in ('title', 'action', 'blocker')} | {'stages': clean, 'status': status, 'updatedAt': datetime.datetime.now().astimezone().isoformat(timespec='seconds')}


def atomic_write(path, data):
    temp = path.with_name(path.name + '.' + secrets.token_hex(5) + '.tmp')
    temp.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
    temp.replace(path)


def start_server(directory, session):
    directory.mkdir(parents=True, exist_ok=True)
    token = secrets.token_urlsafe(24)
    panel = (ROOT / 'panel.html').read_bytes()
    prefix = '/' + token
    state_path = directory / (session + '.json')
    runtime_path = directory / (session + '.runtime.json')

    class Handler(BaseHTTPRequestHandler):
        timeout = 5

        def do_GET(self):
            origin = f'http://127.0.0.1:{self.server.server_port}'
            if self.headers.get('Host') != origin.removeprefix('http://') or self.headers.get('Origin', origin) != origin:
                self.send_error(403)
                return
            if self.path == prefix + '/':
                payload, mime = panel, 'text/html; charset=utf-8'
            elif urlsplit(self.path).path == prefix + '/app/':
                app_file = ROOT / 'app/index.html'
                if not app_file.exists():
                    app_file = ROOT.parent / 'app/index.html'
                if not app_file.exists():
                    self.send_error(404)
                    return
                payload, mime = app_file.read_bytes(), 'text/html; charset=utf-8'
            elif self.path == prefix + '/state':
                try:
                    payload = state_path.read_bytes()
                except OSError:
                    self.send_error(503)
                    return
                mime = 'application/json; charset=utf-8'
            elif self.path == prefix + '/health':
                payload, mime = json.dumps({'session': session, 'version': '0.7.0'}).encode(), 'application/json'
            else:
                self.send_error(404)
                return
            self.server.last_seen = time.monotonic()
            self.send_response(200)
            self.send_header('Content-Type', mime)
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.send_header('Content-Security-Policy', "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'")
            self.send_header('Content-Length', str(len(payload)))
            self.end_headers()
            try:
                self.wfile.write(payload)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def log_message(self, *_):
            pass

    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    server.timeout = 1
    server.last_seen = time.monotonic()
    atomic_write(runtime_path, {'url': f'http://127.0.0.1:{server.server_port}{prefix}/', 'pid': os.getpid()})
    try:
        while time.monotonic() - server.last_seen < 1800:
            server.handle_request()
    finally:
        server.server_close()


def live_url(runtime, session):
    try:
        url = json.loads(runtime.read_text(encoding='utf-8'))['url']
        if not re.fullmatch(r'http://127\.0\.0\.1:[0-9]+/[A-Za-z0-9_-]+/', url):
            return None
        with urlopen(url + 'health', timeout=0.7) as reply:
            data = json.load(reply)
            return url if data.get('session') == session and data.get('version') == '0.7.0' else None
    except (OSError, ValueError, KeyError, URLError):
        return None


def update(directory, session, data, desktop=False):
    state = validate(data)
    directory.mkdir(parents=True, exist_ok=True)
    incoming=directory/(session+'.input.json')
    if incoming.exists():
        revision=json.loads(incoming.read_text(encoding='utf-8-sig')).get('revision','')
        if data.get('inputRevision',revision)!=revision:raise ValueError('New input arrived; progress belongs to an older request')
        state['inputRevision']=revision
    atomic_write(directory / (session + '.json'), state)
    if desktop:
        return {'status': state['status'], 'completed': sum(s['status']=='done' for s in state['stages']), 'total': len(state['stages']), 'display': 'desktop'}
    runtime = directory / (session + '.runtime.json')
    url = live_url(runtime, session)
    if not url:
        cmd = [sys.executable, '-I', str(Path(__file__).resolve()), 'serve', '--session', session, '--data-dir', str(directory)]
        options = {'creationflags': subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS} if os.name == 'nt' else {'start_new_session': True}
        process = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **options)
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            url = live_url(runtime, session)
            if url:
                break
            if process.poll() is not None:
                raise RuntimeError('Progress service failed to start')
            time.sleep(0.1)
        if not url:
            process.terminate()
            raise RuntimeError('Progress service did not respond')
    return {'url': url, 'status': state['status'], 'completed': sum(s['status']=='done' for s in state['stages']), 'total': len(state['stages'])}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['update', 'serve'])
    parser.add_argument('--session', required=True)
    parser.add_argument('--file', type=Path)
    parser.add_argument('--data-dir', type=Path, default=ROOT / 'progress-data')
    parser.add_argument('--desktop', action='store_true', help='Update the native desktop window without starting a web server')
    args = parser.parse_args()
    if not SESSION.fullmatch(args.session):
        parser.error('session must be a UUID')
    if args.action == 'serve':
        start_server(args.data_dir.resolve(), args.session)
    else:
        if not args.file or args.file.stat().st_size > 65536:
            parser.error('a state file up to 64 KiB is required')
        print(json.dumps(update(args.data_dir.resolve(), args.session, json.loads(args.file.read_text(encoding='utf-8-sig')), desktop=args.desktop), ensure_ascii=False))

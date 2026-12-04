"""Identify the visible chat from Codex desktop's own primary-window navigation events."""
from datetime import datetime, timezone
from pathlib import Path
import os
import re
import time


PREFIX = rb'^\d{4}-\d\d-\d\dT[\d:.]+Z info '
NAVIGATION = re.compile(PREFIX + rb'\[electron-message-handler\] IAB_LIFECYCLE received browser sidebar owner sync [^\r\n]*?\bownerRoutePath=(\S+) windowId=(\d+)\s*$')
WINDOW = re.compile(PREFIX + rb'\[window-manager\] window (?:main frame finished load|ready-to-show) appearance=primary .*?\bwindowId=(\d+)\s*$')
SPAN = re.compile(PREFIX + rb'\[electron-message-handler\] client\.performance\.span .*?\brendererWindowAppearance=primary rendererWindowFocused=(true|false) rendererWindowId=(\d+)\b')
CHAT = re.compile(rb'/local/([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})/?(?:[?#].*)?$', re.I)


class ActiveChat:
    def __init__(self, process, root=None):
        self.process = process
        self.root = root or (Path(os.environ['LOCALAPPDATA']) / 'Packages/OpenAI.Codex_2p2nqsd0c76g0/LocalCache/Local/Codex/Logs')
        self.host = None
        self.path = None
        self.backlog = []
        self.offset = 0
        self.skip_line = False
        self.main = None
        self.routes = {}
        self.next_discovery = 0

    def consume(self, line):
        if b'[window-manager]' in line[:75]:
            match = WINDOW.match(line)
            if match:
                self.main = match[1]
        elif b'IAB_LIFECYCLE received browser sidebar owner sync ' in line[:135]:
            match = NAVIGATION.match(line)
            if match:
                chat = CHAT.fullmatch(match[1])
                self.routes[match[2]] = chat[1].decode('ascii').lower() if chat else None
        elif b'client.performance.span ' in line[:110]:
            match = SPAN.match(line)
            if match and (self.main is None or match[1] == b'true'):
                self.main = match[2]

    def read_new_lines(self, path):
        size = path.stat().st_size
        if size < self.offset:
            self.offset = 0
            self.skip_line = False
            self.main = None
            self.routes.clear()
        if size == self.offset:
            return True
        with path.open('rb') as stream:
            stream.seek(self.offset)
            # Bound work per tick. Keep partial lines on disk and ignore oversized records.
            stop = min(size, self.offset + 4 * 1024 * 1024)
            while stream.tell() < stop:
                line = stream.readline(8192)
                if line.endswith(b'\n'):
                    if not self.skip_line:
                        self.consume(line)
                    self.skip_line = False
                elif len(line) == 8192:
                    self.skip_line = True
                else:
                    break
                self.offset = stream.tell()
            return stream.tell() >= size

    def discover(self):
        host = self.process()  # (desktop process ID, creation time)
        if host != self.host:
            self.host, self.path, self.main = host, None, None
            self.routes.clear()
            self.backlog.clear()
        if not host:
            return
        pid, started = host
        pattern = f'codex-desktop-*-{pid}-t0-i1-*.log'
        if self.path is None:
            candidates = self.root.glob('*/*/*/' + pattern)
        else:
            directories = {self.path.parent, self.root / datetime.now().strftime('%Y/%m/%d'),
                           self.root / datetime.now(timezone.utc).strftime('%Y/%m/%d')}
            candidates = (p for directory in directories for p in directory.glob(pattern))
        # A process ID can be reused by a later Codex launch.
        files = sorted((p.stat().st_mtime_ns, p) for p in set(candidates) if p.stat().st_mtime >= started - 2)
        if not files:
            self.path, self.main = None, None
            self.routes.clear()
            self.backlog.clear()
            return
        newest = files[-1][1]
        # A rollover can contain only background events. Recover the last navigation
        # from earlier segments of this launch without replaying old pages in the UI.
        launch = newest.name.split('-t0-')[0]
        segments = [p for _, p in files if p.name.startswith(launch + '-t0-')]
        if self.path in segments:
            self.backlog = segments[segments.index(self.path) + 1:]
        elif self.path != newest:
            self.path, self.offset, self.skip_line = segments[0], 0, False
            self.backlog = segments[1:]
            self.main = None
            self.routes.clear()

    def current(self):
        try:
            if time.monotonic() >= self.next_discovery:
                self.next_discovery = time.monotonic() + 2
                self.discover()
            if self.path and not self.read_new_lines(self.path):
                return False, None
            if self.backlog:
                self.path, self.offset, self.skip_line = self.backlog.pop(0), 0, False
                return False, None
        except OSError:
            self.path, self.main = None, None
            self.routes.clear()
            self.backlog.clear()
        return self.main in self.routes, self.routes.get(self.main)

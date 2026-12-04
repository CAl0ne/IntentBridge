"""Regression tests for the Windows desktop navigation signal."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from active_chat import ActiveChat


STAMP = b'2026-12-04T10:01:02.000Z info '
PRIMARY = STAMP + b'[window-manager] window ready-to-show appearance=primary hostId=local webContentsId=4 windowId=4\n'
A = '11111111-1111-4111-8111-111111111111'
B = '22222222-2222-4222-8222-222222222222'


def event(route, window=4):
    return STAMP + (f'[electron-message-handler] IAB_LIFECYCLE received browser sidebar owner sync '
                    f'browserTabId=null conversationId=other originWebContentsId={window} '
                    f'ownerRoutePath={route} windowId={window}\n').encode()


class RouteTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.directory = root / '2026/12/04'
        self.directory.mkdir(parents=True)
        self.path = self.directory / 'codex-desktop-test-123-t0-i1-123000-0.log'
        self.reader = ActiveChat(lambda: (123, 0), root)

    def append(self, data):
        with self.path.open('ab') as stream:
            stream.write(data)

    def test_background_events_partial_lines_and_other_pages(self):
        self.append(PRIMARY + event('/local/' + A))
        self.assertEqual(self.reader.current(), (True, A))
        self.append(event('/local/' + B, 8) + STAMP + b'[other] ' + event('/local/' + B))
        self.assertEqual(self.reader.current(), (True, A))
        switch = event('/local/' + B + '?hostId=local')
        self.append(switch[:-5])
        self.assertEqual(self.reader.current(), (True, A))
        self.append(switch[-5:])
        self.assertEqual(self.reader.current(), (True, B))
        self.append(event('/settings/general-settings'))
        self.assertEqual(self.reader.current(), (True, None))
        self.append(event('/local/' + A))
        self.assertEqual(self.reader.current(), (True, A))
        self.reader.process = lambda: None
        self.reader.next_discovery = 0
        self.assertEqual(self.reader.current(), (False, None))

    def test_restart_after_rotation_and_switch_without_new_input(self):
        self.append(PRIMARY + event('/local/' + B))
        self.path = self.path.with_name('codex-desktop-test-123-t0-i1-123000-1.log')
        self.append(b'unrelated record\n')
        self.reader.current()
        self.assertEqual(self.reader.current(), (True, B))
        self.append(event('/local/' + A))
        self.assertEqual(self.reader.current(), (True, A))


if __name__ == '__main__':
    unittest.main()

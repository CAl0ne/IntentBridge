"""Native Qt Quick companion displaying requirements clarified in Codex."""
import argparse
import json
import os
from pathlib import Path
import sys
import time

from PySide6.QtCore import Qt, QUrl, QTimer, QLockFile, QObject, QEvent
from PySide6.QtGui import QColor, QIcon
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon
from PySide6.QtQuick import QQuickView
from PySide6.QtQuickControls2 import QQuickStyle
from qt_backend import Backend
from qt_attachment import Attachment
from active_chat import ActiveChat
from native_windows import NativeWindows
from turn_activity import TurnActivity

BASE=Path(getattr(sys,'_MEIPASS',str(Path(__file__).resolve().parent)))

# The threaded render loop can stall when successive Windows tool windows are shown.
# Keep rendering on the GUI thread for this small overlay. Explicit Qt settings win.
os.environ.setdefault('QSG_RENDER_LOOP','basic')


def make_view(backend):
    view=QQuickView()
    view.setTitle('需求助手 · 对话工具条')
    view.setFlags(Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
    view.setColor(QColor('transparent'))
    view.setResizeMode(QQuickView.SizeRootObjectToView)
    view.setIcon(QIcon(str(BASE/'intake.ico')))
    view.rootContext().setContextProperty('backend',backend)
    view.rootContext().setContextProperty('appWindow',view)
    view.setSource(QUrl.fromLocalFile(str(BASE/'qml/Main.qml')))
    if view.status()==QQuickView.Error:
        raise RuntimeError('\n'.join(error.toString() for error in view.errors()))
    return view


class TrayController(QObject):
    def __init__(self, app, view, backend, attachment):
        super().__init__(app)
        self.view = view
        self.attachment = attachment
        self.menu = QMenu()
        self.restore_action = self.menu.addAction('显示顶部条')
        self.restore_action.triggered.connect(attachment.restore_from_tray)
        self.menu.addSeparator()
        self.exit_action = self.menu.addAction('退出意桥')
        self.exit_action.triggered.connect(lambda: app.exit(0))
        self.icon = QSystemTrayIcon(view.icon(), self)
        self.icon.setToolTip('意桥 · 需求助手')
        self.icon.setContextMenu(self.menu)
        self.icon.activated.connect(self.activated)
        backend.hideRequested.connect(attachment.hide_to_tray)
        view.installEventFilter(self)
        app.aboutToQuit.connect(self.icon.hide)
        self.icon.show()

    def activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.attachment.restore_from_tray()

    def eventFilter(self, watched, event):
        if watched is self.view and event.type() == QEvent.Type.Close:
            event.ignore()
            self.attachment.hide_to_tray()
            return True
        return super().eventFilter(watched, event)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--session');parser.add_argument('--data-dir',type=Path)
    parser.add_argument('--standalone',action='store_true');parser.add_argument('--self-test',action='store_true')
    parser.add_argument('--self-test-report',type=Path)
    args=parser.parse_args()
    QQuickStyle.setStyle('Basic')
    app=QApplication(sys.argv);app.setApplicationName('需求助手');app.setOrganizationName('TaskIntake')
    app.setQuitOnLastWindowClosed(False)
    if args.self_test:
        import tempfile
        with tempfile.TemporaryDirectory() as temporary:
            folder=Path(temporary);sid='99999999-9999-4999-8999-999999999999'
            (folder/(sid+'.input.json')).write_text(json.dumps({'revision':'one','original':'测试'}),encoding='utf-8')
            backend=Backend(folder,sid,active_route=lambda:(True,sid));view=make_view(backend)
            backend.showList();assert backend.currentPage=='list' and len(backend.chats)==1
            backend.selectChat(sid);assert backend.currentPage=='details'
            backend.toggleExpanded();backend.toggleExpanded();assert backend.currentPage=='details'
            from answer_bridge import write
            write(folder/(sid+'.intake.json'),{'inputRevision':'one','question':{'text':'测试问题','why':'验证打包的问答卡','example':'示例'}})
            backend.poll();backend.selectChat(sid);assert backend.currentPage=='details'
            assert view.rootObject().findChild(object,'answerEditor') is None
            assert view.rootObject().findChild(object,'sendAnswerButton') is None
            assert view.rootObject().findChild(object,'currentQuestionText').property('text')=='测试问题'
            backend.collapse()
            view.resize(688,542);view.setPosition(-10000,-10000);view.show()
            changed_at=[];started=[]
            def new_input():
                started.append(time.perf_counter())
                write(folder/(sid+'.input.json'),{'revision':'two','original':'新输入：中文 & <tag>','receivedAt':time.time()})
            def observed():
                if started and backend.detail.get('inputRevision')=='two' and not changed_at:
                    changed_at.append((time.perf_counter()-started[0])*1000)
            backend.changed.connect(observed)
            backend.timer.stop()  # The file watcher must deliver this, not the one-second fallback.
            QTimer.singleShot(200,new_input)
            QTimer.singleShot(900,app.quit);app.exec()
            assert view.rootObject().findChild(object,'conversationList') is not None
            assert changed_at and backend.detail['capsuleStatus']=='已收到'
            assert view.rootObject().findChild(object,'capsuleStatus').property('text')=='已收到'
            assert not backend.detail['stages'] and not backend.expanded
            attachment=Attachment(view, backend, standalone=True)
            tray=TrayController(app,view,backend,attachment)
            assert tray.icon.isVisible() and not tray.icon.icon().isNull()
            import ctypes
            styles=ctypes.windll.user32.GetWindowLongW(int(view.winId()),-20)
            assert styles & 0x80 and not styles & 0x40000  # WS_EX_TOOLWINDOW, WS_EX_APPWINDOW
            backend.hideToTray()
            write(folder/(sid+'.input.json'),{'revision':'three','original':'后台更新'})
            backend.poll();attachment.refresh()
            assert not view.isVisible() and backend.detail['inputRevision']=='three'
            tray.restore_action.trigger()
            assert view.isVisible() and backend.detail['original']=='后台更新'
            view.close();attachment.refresh()
            assert attachment.hidden_to_tray and not view.isVisible()
            # Exercise the exit menu through the event loop; a timeout would return 1.
            QTimer.singleShot(50,tray.exit_action.trigger)
            QTimer.singleShot(1500,lambda:app.exit(1))
            assert app.exec()==0
            attachment.stop();view.hide();view.setSource(QUrl());backend.timer.stop()
            if args.self_test_report:
                args.self_test_report.write_text(json.dumps({'status':'passed','watcherRefreshMs':round(changed_at[0],1),
                    'checks':['qml-load','navigation','question-in-summary','no-answer-controls','new-input-receipt','watcher-without-polling','taskbar-style','hide-to-tray','hidden-sync','tray-restore','window-close-to-tray','tray-exit']}),encoding='utf-8')
        print('PASS: Qt/QML load, native view, navigation, read-only question summary and input receipt')
        return
    home=Path(os.environ.get('CODEX_HOME',str(Path.home()/'.codex')))
    folder=args.data_dir or home/'hooks/codex-task-intake/progress-data';folder.mkdir(parents=True,exist_ok=True)
    lock=QLockFile(str(folder/'desktop-qt.lock'))
    if not lock.tryLock(0):return
    configured=None
    if not args.session and not args.data_dir and not (folder/'desktop-view.json').exists():
        try:configured=json.loads((Path(sys.executable).parent/'desktop.json').read_text(encoding='utf-8-sig')).get('session')
        except (OSError,ValueError,AttributeError):pass
    api=NativeWindows()
    routes=ActiveChat(api.route_process)
    backend=Backend(folder,args.session or configured,active_route=routes.current,activity=TurnActivity(home));view=make_view(backend)
    attachment=Attachment(view,backend,api=api,standalone=args.standalone)
    tray=TrayController(app,view,backend,attachment)
    app.aboutToQuit.connect(attachment.stop)
    result=app.exec();view.hide();view.setSource(QUrl());lock.unlock()
    return result


if __name__=='__main__':
    try:sys.exit(main() or 0)
    except Exception:
        import traceback
        if '--self-test' in sys.argv:raise
        home=Path(os.environ.get('CODEX_HOME',str(Path.home()/'.codex')))
        log=home/'hooks/codex-task-intake/desktop-qt-error.log';log.parent.mkdir(parents=True,exist_ok=True)
        log.write_text(traceback.format_exc(),encoding='utf-8')
        import ctypes
        ctypes.windll.user32.MessageBoxW(None,'启动失败，详情已写入：\n'+str(log),'需求助手',0x10)
        sys.exit(1)

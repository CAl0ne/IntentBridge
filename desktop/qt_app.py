"""Native Qt Quick companion with question-bound answers for the originating chat."""
import argparse
import json
import os
from pathlib import Path
import sys

from PySide6.QtCore import Qt, QUrl, QTimer, QLockFile
from PySide6.QtGui import QGuiApplication, QColor, QIcon
from PySide6.QtQuick import QQuickView
from PySide6.QtQuickControls2 import QQuickStyle
from qt_backend import Backend
from qt_attachment import Attachment

BASE=Path(getattr(sys,'_MEIPASS',str(Path(__file__).resolve().parent)))


def make_view(backend):
    view=QQuickView()
    view.setTitle('需求助手 · 对话工具条')
    view.setFlags(Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
    view.setColor(QColor('transparent'))
    view.setResizeMode(QQuickView.SizeRootObjectToView)
    view.setIcon(QIcon(str(BASE/'intake.ico')))
    view.rootContext().setContextProperty('backend',backend)
    view.rootContext().setContextProperty('appWindow',view)
    view.setSource(QUrl.fromLocalFile(str(BASE/'qml/Main.qml')))
    if view.status()==QQuickView.Error:
        raise RuntimeError('\n'.join(error.toString() for error in view.errors()))
    return view


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--session');parser.add_argument('--data-dir',type=Path)
    parser.add_argument('--standalone',action='store_true');parser.add_argument('--self-test',action='store_true')
    args=parser.parse_args()
    QQuickStyle.setStyle('Basic')
    app=QGuiApplication(sys.argv);app.setApplicationName('需求助手');app.setOrganizationName('TaskIntake')
    app.setQuitOnLastWindowClosed(False)
    if args.self_test:
        import tempfile
        with tempfile.TemporaryDirectory() as temporary:
            folder=Path(temporary);sid='99999999-9999-4999-8999-999999999999'
            (folder/(sid+'.input.json')).write_text(json.dumps({'revision':'one','original':'测试'}),encoding='utf-8')
            backend=Backend(folder,sid);view=make_view(backend)
            backend.showList();assert backend.currentPage=='list' and len(backend.chats)==1
            backend.selectChat(sid);assert backend.currentPage=='details'
            backend.toggleExpanded();backend.toggleExpanded();assert backend.currentPage=='list'
            from answer_bridge import write
            write(folder/(sid+'.intake.json'),{'inputRevision':'one','question':{'text':'测试问题','why':'验证打包的问答卡','example':'示例'}})
            backend.poll();assert backend.currentPage=='question'
            editor=view.rootObject().findChild(object,'answerEditor')
            editor.setProperty('text','打包检查')
            assert backend.detail['answer']['text']=='打包检查'
            view.resize(688,542);view.setPosition(-10000,-10000);view.show()
            QTimer.singleShot(700,app.quit);app.exec()
            assert view.rootObject().findChild(object,'conversationList') is not None
            view.hide();view.setSource(QUrl());backend.timer.stop()
        print('PASS: Qt/QML load, native view, navigation, question card and draft persistence')
        return
    home=Path(os.environ.get('CODEX_HOME',str(Path.home()/'.codex')))
    folder=args.data_dir or home/'hooks/codex-task-intake/progress-data';folder.mkdir(parents=True,exist_ok=True)
    lock=QLockFile(str(folder/'desktop-qt.lock'))
    if not lock.tryLock(0):return
    configured=None
    if not args.session and not args.data_dir and not (folder/'desktop-view.json').exists():
        try:configured=json.loads((Path(sys.executable).parent/'desktop.json').read_text(encoding='utf-8-sig')).get('session')
        except (OSError,ValueError,AttributeError):pass
    backend=Backend(folder,args.session or configured);view=make_view(backend)
    attachment=Attachment(view,backend,standalone=args.standalone)
    backend.quitRequested.connect(app.quit)
    view.closing.connect(app.quit)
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

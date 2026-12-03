"""Qt integration checks use temporary chat data and a dedicated host window."""
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QUrl, QObject, QPoint, QPointF
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickView
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtTest import QTest
from qt_backend import Backend
from qt_app import make_view
from qt_attachment import Attachment, layout
from native_windows import NativeWindows
import answer_bridge

QQuickStyle.setStyle('Basic')
APP=QGuiApplication.instance() or QGuiApplication([])
APP.setQuitOnLastWindowClosed(False)
A='11111111-1111-4111-8111-111111111111'
B='22222222-2222-4222-8222-222222222222'


class QtTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.folder=Path(self.tmp.name);self.sequence=1700000000000000000
        self.backend=Backend(self.folder)
        self.addCleanup(self.backend.timer.stop);self.addCleanup(self.backend.debounce.stop);self.addCleanup(self.backend.alert_timer.stop)

    def test_island_only_announces_key_events_once(self):
        self.chat(A,'当前任务');self.backend.poll()
        self.assertFalse(self.backend.noticeActive)
        self.put(A,'.json',{'status':'running','action':'普通进度更新','stages':[]});self.backend.poll()
        self.assertFalse(self.backend.noticeActive)
        self.put(A,'.json',{'status':'waiting','blocker':'需要补充日志','stages':[]});self.backend.poll()
        self.assertEqual(self.backend.islandNotice['kind'],'blocked')
        self.backend.alert_timer.setInterval(30);self.backend.alert_timer.start();QTest.qWait(60)
        self.assertFalse(self.backend.noticeActive)
        self.backend.poll();self.assertFalse(self.backend.noticeActive)
        self.put(A,'.json',{'status':'done','action':'完成检查','stages':[]});self.backend.poll()
        self.assertEqual(self.backend.islandNotice['kind'],'done')
        self.backend.dismissNotice();self.put(A,'.json',{'status':'done','action':'补充完成说明','stages':[]});self.backend.poll()
        self.assertFalse(self.backend.noticeActive)

    def test_island_background_notice_cannot_replace_answer(self):
        self.chat(A,'当前任务');self.chat(B,'后台任务');self.backend.poll();self.backend.selectChat(A)
        self.backend.toggleExpanded()
        self.put(B,'.json',{'status':'failed','action':'后台失败','stages':[]});self.backend.poll()
        self.assertEqual(self.backend.session,A);self.assertEqual(self.backend.islandNotice['session'],B)
        self.backend.openNotice();self.assertEqual(self.backend.session,B);self.assertTrue(self.backend.expanded)
        question={'text':'需要哪个范围？','why':'确认目标','example':'当前模块'}
        self.put(B,'.intake.json',{'inputRevision':'one','title':'后台任务','question':question});self.backend.poll()
        self.backend.saveAnswer(B,self.backend.detail['questionId'],'正在填写')
        self.put(A,'.json',{'status':'done','action':'任务完成','stages':[]});self.backend.poll()
        self.assertFalse(self.backend.noticeActive);self.assertEqual(self.backend.detail['answer']['text'],'正在填写')
        self.put(B,'.intake.json',{'inputRevision':'one','title':'后台任务','question':None});self.backend.poll()
        self.assertFalse(self.backend.expanded)

    def test_island_width_animation_and_transparent_input_mask(self):
        self.chat(A,'短胶囊');self.backend.poll();view=make_view(self.backend)
        controller=Attachment(view,self.backend,standalone=True)
        self.addCleanup(lambda:view.setSource(QUrl()));self.addCleanup(view.hide);self.addCleanup(controller.stop)
        QTest.qWait(350);capsule=view.rootObject().findChild(QObject,'capsule')
        root=view.rootObject();label=root.findChild(QObject,'capsuleText')
        def centered():
            center=label.mapToScene(QPointF(label.width()/2,label.height()/2))
            self.assertAlmostEqual(center.x(),view.width()/2,delta=1)
            self.assertAlmostEqual(center.y(),capsule.y()+26,delta=1)
        centered()
        self.assertAlmostEqual(capsule.width(),260,delta=1)
        self.assertLess(view.mask().boundingRect().width(),view.width())
        self.assertFalse(view.mask().contains(QPoint(0,0)))
        self.put(A,'.json',{'status':'done','action':'检查已完成','stages':[]});self.backend.poll();QTest.qWait(65)
        self.assertGreater(capsule.width(),260);self.assertLess(capsule.width(),460)
        QTest.qWait(300);self.assertAlmostEqual(capsule.width(),460,delta=1)
        centered()
        self.backend.dismissNotice();QTest.qWait(320);self.assertAlmostEqual(capsule.width(),260,delta=1)
        self.backend.showList();QTest.qWait(320)
        self.assertAlmostEqual(capsule.width(),view.width()-48,delta=1)
        self.assertEqual(view.mask().boundingRect().width(),view.width())
        panel=root.findChild(QObject,'conversationPanel')
        self.assertEqual(panel.parentItem(),capsule)
        self.assertAlmostEqual(panel.y()+panel.height(),capsule.height(),delta=1)
        self.assertAlmostEqual(capsule.x()+capsule.width()/2,view.width()/2,delta=1)
        root.setProperty('panelAbove',True);QTest.qWait(30)
        header_bottom=capsule.y()+capsule.height()
        self.backend.collapse();QTest.qWait(165)
        self.assertAlmostEqual(capsule.y()+capsule.height(),header_bottom,delta=1)

    def test_outside_click_collapses_without_losing_draft_or_reopening(self):
        self.chat(A,'填写问题')
        self.put(A,'.intake.json',{'inputRevision':'one','title':'填写问题','question':{'text':'需要哪个范围？'}})
        self.backend.poll();qid=self.backend.detail['questionId'];self.backend.saveAnswer(A,qid,'只处理当前模块')
        class Fixture(NativeWindows):
            listener=None
            def watch_click(self,notify):self.listener=notify
            def unwatch_click(self):self.listener=None
            def owned_popup_at(self,point,owner):return False
        view=make_view(self.backend);api=Fixture();controller=Attachment(view,self.backend,api,standalone=True)
        self.addCleanup(lambda:view.setSource(QUrl()));self.addCleanup(view.hide);self.addCleanup(controller.stop)
        QTest.qWait(320);bounds,_=api.bounds(int(view.winId()));dpr=view.devicePixelRatio()
        def press(x,y):controller.pointer_pressed(round(bounds[0]+x*dpr),round(bounds[1]+y*dpr))
        self.assertIsNotNone(api.listener)
        press(60,45);self.assertTrue(self.backend.expanded)  # Capsule, including the drag area.
        press(90,220);self.assertTrue(self.backend.expanded)  # Inside the question card.
        controller.drag=((0,0),bounds);press(-40,50);self.assertTrue(self.backend.expanded)
        controller.drag=None;press(100,82);self.assertTrue(self.backend.expanded)  # The question now lives inside one continuous island.
        press(8,82)  # Shadow/blank space outside the island.
        self.assertFalse(self.backend.expanded);self.assertIsNone(api.listener)
        self.backend.poll();self.assertFalse(self.backend.expanded)
        self.assertEqual(answer_bridge.record(self.folder,A,qid)['text'],'只处理当前模块')
        self.assertEqual(answer_bridge.record(self.folder,A,qid)['status'],'draft')
        self.backend.toggleExpanded();QTest.qWait(320)
        view.hide();press(-40,-40)  # A queued outside click still dismisses after a foreground switch.
        self.assertFalse(self.backend.expanded)
        view.show();self.backend.alert={'session':A,'kind':'done'};self.backend.changed.emit()
        press(-40,-40);self.assertFalse(self.backend.noticeActive)

    def put(self,sid,suffix,value):
        path=self.folder/(sid+suffix);path.write_text(json.dumps(value,ensure_ascii=False),encoding='utf-8')
        self.sequence+=1000000000;os.utime(path,ns=(self.sequence,self.sequence))

    def chat(self,sid,title,revision='one'):
        self.put(sid,'.input.json',{'revision':revision,'original':title+'原话'})
        self.put(sid,'.intake.json',{'inputRevision':revision,'title':title,'summary':title+'整理','executionPrompt':title+'执行稿','question':None,'draftId':sid})
        self.put(sid,'.json',{'status':'running','stages':[{'name':'分析','status':'done'},{'name':'实施','status':'running'}]})

    def test_list_first_and_selection_isolation(self):
        self.chat(A,'聊天甲');self.chat(B,'聊天乙');self.backend.poll()
        self.backend.toggleExpanded()
        self.assertEqual(self.backend.currentPage,'list');self.assertEqual(len(self.backend.chats),2)
        self.backend.selectChat(A)
        self.assertEqual(self.backend.detail['prompt'],'聊天甲执行稿')
        self.assertEqual(self.backend.currentPage,'details');self.assertFalse(self.backend.followLatest)
        self.backend.toggleExpanded();self.backend.toggleExpanded()
        self.assertEqual(self.backend.currentPage,'list')
        self.chat(B,'聊天乙追加','two');self.backend.poll()
        self.assertEqual(self.backend.session,A)
        self.backend.setFollow(True);self.assertEqual(self.backend.session,B)
        self.put(A,'.json',{'status':'done','stages':[]});self.backend.poll()
        self.assertEqual(self.backend.session,B)

    def test_corruption_and_stale_draft_guards(self):
        self.chat(A,'聊天甲');self.backend.poll()
        self.chat(B,'聊天乙');(self.folder/(B+'.intake.json')).write_text('{bad',encoding='utf-8')
        self.backend.poll();self.backend.selectChat(B)
        self.assertTrue(self.backend.detail['error']);self.assertFalse(self.backend.detail['canCopy'])
        self.assertEqual(self.backend.detail['prompt'],'')
        self.chat(B,'聊天乙恢复');self.backend.poll()
        self.assertFalse(self.backend.detail['error'])
        self.put(B,'.input.json',{'revision':'new','original':'新的要求'});self.backend.poll()
        self.assertTrue(self.backend.detail['stale']);self.assertFalse(self.backend.detail['canCopy'])
        self.assertEqual(self.backend.detail['fraction'],0)

    def test_new_chat_discovery_receipt_and_saved_selection(self):
        self.assertEqual(self.backend.chats,[])
        self.chat(A,'聊天甲');self.backend.poll()
        self.put(A,'.delivery.json',{'status':'received','inputRevision':'one','draftId':A});self.backend.poll()
        self.assertEqual(self.backend.detail['flow'],'Codex 已收到整理稿')
        self.backend.selectChat(A)
        config=json.loads((self.folder/'desktop-view.json').read_text())
        self.assertEqual(config,{'session':A,'followLatest':False})

    def test_question_auto_open_once_and_revision_isolation(self):
        self.chat(A,'排查问题')
        question={'text':'出问题的是哪个项目？','why':'定位文件','example':'本地路径'}
        self.put(A,'.intake.json',{'inputRevision':'one','title':'排查问题','question':question})
        self.backend.poll();qid=self.backend.detail['questionId']
        self.assertTrue(self.backend.expanded);self.assertEqual(self.backend.currentPage,'question')
        self.backend.saveAnswer(A,qid,'D:\\project')
        self.chat(B,'其他聊天');self.backend.poll()
        self.assertEqual(self.backend.session,A)  # New background input cannot replace the answer being edited.
        self.assertEqual(self.backend.detail['answer']['text'],'D:\\project')
        self.backend.toggleExpanded();self.backend.poll();self.assertFalse(self.backend.expanded)
        self.chat(B,'其他聊天');self.backend.poll()
        self.assertEqual(self.backend.session,B)
        self.backend.selectChat(A)
        self.assertEqual(self.backend.detail['answer']['text'],'D:\\project')
        self.assertEqual(self.backend.currentPage,'question')
        self.backend.toggleExpanded();self.backend.poll();self.assertFalse(self.backend.expanded)
        self.put(A,'.input.json',{'revision':'two','original':'新的要求'});self.backend.poll()
        self.assertEqual(self.backend.detail['questionId'],'')
        self.backend.submitAnswer(A,qid,'不应发送')
        self.assertEqual(answer_bridge.record(self.folder,A,qid)['status'],'draft')

    def test_qml_answer_field_saves_without_sending(self):
        self.chat(A,'排查代码问题')
        self.put(A,'.intake.json',{'inputRevision':'one','title':'排查代码问题','question':{'text':'出问题的是哪个项目或代码文件？','why':'找到文件才能检查','example':'填写项目路径'}})
        self.backend.poll();view=make_view(self.backend)
        self.addCleanup(lambda:view.setSource(QUrl()));self.addCleanup(view.hide)
        view.resize(388,542);view.show();QTest.qWait(80)
        editor=view.rootObject().findChild(QObject,'answerEditor');editor.setProperty('text','D:\\project')
        QTest.qWait(80);qid=self.backend.detail['questionId']
        self.assertEqual(answer_bridge.record(self.folder,A,qid)['text'],'D:\\project')
        send=view.rootObject().findChild(QObject,'sendAnswerButton');self.assertFalse(send.property('enabled'))
        answer_bridge.write(self.folder/(A+'.answer-listener.json'),{'questionId':qid,'expires':time.time()+3})
        self.backend.poll();QTest.qWait(50);self.assertTrue(send.property('enabled'))
        self.assertGreater(editor.width(),250)
        self.backend.submitAnswer(A,qid,editor.property('text'));QTest.qWait(30)
        self.assertEqual(answer_bridge.record(self.folder,A,qid)['status'],'queued')
        self.assertTrue(editor.property('readOnly'))

    def test_qml_animation_and_widths(self):
        self.chat(A,'非常长的聊天标题，用于确认按钮和对话列表布局不会相互挤压');self.backend.poll()
        view=make_view(self.backend);self.addCleanup(lambda:view.setSource(QUrl()));self.addCleanup(view.hide)
        view.setPosition(60,60);view.resize(688,100);view.show();QTest.qWait(120)
        root=view.rootObject()
        self.backend.showList();view.resize(688,542);QTest.qWait(60)
        self.assertGreater(root.property('reveal'),0)
        QTest.qWait(200);self.assertAlmostEqual(root.property('reveal'),1,places=2)
        self.assertIsNotNone(root.findChild(QObject,'conversationList'))
        for width in (688,528,388):
            view.resize(width,542);QTest.qWait(40)
            chat=root.findChild(QObject,'chatTitle');expand=root.findChild(QObject,'expandButton')
            self.assertGreater(chat.width(),20)
            self.assertLessEqual(chat.x()+chat.width(),expand.x())
            self.assertGreater(root.findChild(QObject,'closeButton').width(),35)
        print('Qt graphics API:',view.rendererInterface().graphicsApi().name)

    def test_native_follow_lifecycle(self):
        host_source=self.folder/'host.qml';host_source.write_text('import QtQuick\nRectangle {width:900;height:680;color:"#e8e8e8"}',encoding='utf-8')
        host=QQuickView();host.setTitle('Qt 跟随测试宿主');host.setSource(QUrl.fromLocalFile(str(host_source)));host.setPosition(120,120);host.show();QTest.qWait(80)
        self.addCleanup(host.close)
        target=(int(host.winId()),os.getpid())
        class Fixture(NativeWindows):
            active=True;missing=False
            def discover(self):return (None,0) if self.missing else (target,1)
            def valid(self,target):return not self.missing and super().valid(target)
            def foreground_matches(self,hwnd):return self.active
        view=make_view(self.backend);api=Fixture();controller=Attachment(view,self.backend,api)
        self.addCleanup(lambda:view.setSource(QUrl()));self.addCleanup(view.hide);self.addCleanup(controller.stop)
        QTest.qWait(80)
        for i in range(12):
            host.setPosition(140+i*3,140+i*2);QTest.qWait(20)
        controller.refresh()
        expected,_,_=layout(*api.bounds(target[0]),view.devicePixelRatio(),False)
        actual,_=api.bounds(int(view.winId()))
        self.assertEqual(actual[:2],expected[:2])
        dpr=view.devicePixelRatio();pressed=(actual[0]+64*dpr,actual[1]+45*dpr)
        pointer=[round(pressed[0]+65),round(pressed[1]+40)];api.cursor=lambda:tuple(pointer)
        # Input can queue while the OS pointer has already moved: preserve the event's start.
        self.backend.startMove(64,45);controller.move_pointer()
        moved,_=api.bounds(int(view.winId()))
        self.assertEqual(moved[:2],(actual[0]+65,actual[1]+40))
        controller.refresh();self.assertIsNotNone(controller.drag)
        controller.end_move();self.assertIsNotNone(controller.placement)
        saved=json.loads((self.folder/'desktop-placement.json').read_text())
        self.assertEqual(saved,controller.placement)
        host.setPosition(host.x()+30,host.y()+20);QTest.qWait(60);controller.refresh()
        relocated,_=api.bounds(int(view.winId()))
        self.assertEqual(relocated[:2],(moved[0]+30,moved[1]+20))
        controller.reset_position();self.assertIsNone(controller.placement)
        self.assertEqual(json.loads((self.folder/'desktop-placement.json').read_text()),{})
        self.backend.showList();QTest.qWait(200);self.assertTrue(controller.allocated)
        self.backend.toggleExpanded();QTest.qWait(220);self.assertFalse(controller.allocated)
        api.active=False;controller.refresh();self.assertFalse(view.isVisible())
        api.active=True;controller.refresh();self.assertTrue(view.isVisible())
        host.showMinimized();QTest.qWait(80);controller.refresh();self.assertFalse(view.isVisible())
        host.showNormal();QTest.qWait(80);controller.refresh();self.assertTrue(view.isVisible())
        api.missing=True;controller.next_scan=0;controller.refresh();self.assertTrue(view.isVisible())
        controller.toggle_attachment();self.assertFalse(self.backend.attached)


if __name__=='__main__':unittest.main()

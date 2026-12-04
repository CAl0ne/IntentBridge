"""Qt integration checks use temporary chat data and a dedicated host window."""
import json
from ctypes.wintypes import POINT
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QUrl, QObject, QPoint, QPointF
from PySide6.QtWidgets import QApplication
from PySide6.QtQuick import QQuickView
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtTest import QTest
from qt_backend import Backend
from qt_app import make_view
from qt_attachment import Attachment, layout
from native_windows import NativeWindows
import answer_bridge

QQuickStyle.setStyle('Basic')
APP=QApplication.instance() or QApplication([])
APP.setQuitOnLastWindowClosed(False)
A='11111111-1111-4111-8111-111111111111'
B='22222222-2222-4222-8222-222222222222'


class QtTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.folder=Path(self.tmp.name);self.sequence=1700000000000000000
        self.viewed=A
        self.backend=Backend(self.folder,active_route=lambda:(True,self.viewed))
        self.addCleanup(self.backend.route_timer.stop)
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

    def test_background_notice_does_not_replace_open_summary(self):
        self.chat(A,'当前任务');self.chat(B,'后台任务');self.backend.poll();self.backend.setFollow(False);self.backend.selectChat(A)
        self.backend.toggleExpanded()
        self.put(B,'.json',{'status':'failed','action':'后台失败','stages':[]});self.backend.poll()
        self.assertEqual(self.backend.session,A);self.assertEqual(self.backend.islandNotice['session'],B)
        self.backend.openNotice();self.assertEqual(self.backend.session,B);self.assertTrue(self.backend.expanded)
        question={'text':'需要哪个范围？','why':'确认目标','example':'当前模块'}
        self.put(B,'.intake.json',{'inputRevision':'one','title':'后台任务','question':question});self.backend.poll()
        self.put(A,'.json',{'status':'done','action':'任务完成','stages':[]});self.backend.poll()
        self.assertFalse(self.backend.noticeActive);self.assertEqual(self.backend.session,B)
        self.assertEqual(self.backend.currentPage,'details')
        self.put(B,'.intake.json',{'inputRevision':'one','title':'后台任务','summary':'已确认当前模块','question':None});self.backend.poll()
        self.assertTrue(self.backend.expanded);self.assertEqual(self.backend.detail['summary'],'已确认当前模块')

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
        controller.maintenance.stop()  # Standalone normally forces the panel below the bar.
        root.setProperty('panelAbove',True);QTest.qWait(30)
        header_bottom=capsule.y()+capsule.height()
        self.backend.collapse();QTest.qWait(240)
        self.assertAlmostEqual(capsule.y()+capsule.height(),header_bottom,delta=1)
        self.assertTrue(view.mask().contains(QPoint(view.width()//2,int(header_bottom-20))))
        self.assertFalse(view.mask().contains(QPoint(view.width()//2,80)))

    def test_outside_click_collapses_without_losing_draft_or_reopening(self):
        self.chat(A,'填写问题')
        self.put(A,'.intake.json',{'inputRevision':'one','title':'填写问题','question':{'text':'需要哪个范围？'}})
        self.backend.poll();qid=self.backend.detail['questionId'];answer_bridge.save(self.folder,A,qid,'只处理当前模块');self.backend.selectChat(A)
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
        self.backend.showList();self.backend.setFollow(False)
        self.assertEqual(self.backend.currentPage,'list');self.assertEqual(len(self.backend.chats),2)
        self.backend.selectChat(A)
        self.assertEqual(self.backend.detail['prompt'],'聊天甲执行稿')
        self.assertEqual(self.backend.currentPage,'details');self.assertFalse(self.backend.followLatest)
        self.backend.toggleExpanded();self.backend.toggleExpanded()
        self.assertEqual(self.backend.currentPage,'list')
        self.chat(B,'聊天乙追加','two');self.backend.poll()
        self.assertEqual(self.backend.session,A)
        self.viewed=B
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
        self.backend.setFollow(False);self.backend.selectChat(A)
        config=json.loads((self.folder/'desktop-view.json').read_text())
        self.assertEqual(config,{'session':A,'followActiveChat':False})

    def test_view_switch_drives_summary_even_with_background_input_and_notices(self):
        self.chat(A,'甲');self.chat(B,'乙');self.backend.poll()
        self.backend.toggleExpanded()
        self.assertEqual(self.backend.currentPage,'details')
        self.assertEqual(self.backend.detail['summary'],'甲整理')
        self.viewed=B;self.backend.refresh_route()
        self.assertEqual(self.backend.detail['summary'],'乙整理')
        self.backend.collapse()
        self.chat(A,'后台更新','two');self.backend.poll()
        self.put(A,'.json',{'status':'done','stages':[]});self.backend.poll()
        self.assertFalse(self.backend.noticeActive)
        self.assertEqual(self.backend.detail['summary'],'乙整理')
        self.viewed=A;self.backend.refresh_route()
        self.assertEqual(self.backend.detail['summary'],'后台更新整理')
        self.viewed='33333333-3333-4333-8333-333333333333';self.backend.refresh_route()
        self.assertTrue(self.backend.detail['empty'])
        self.assertNotIn('summary',self.backend.detail)
        self.assertEqual(len(self.backend.chats),2)
        self.viewed=None;self.backend.refresh_route()
        self.assertTrue(self.backend.detail['empty'])

    def test_question_notice_opens_summary_and_new_input_invalidates_it(self):
        self.chat(A,'排查问题');self.backend.poll()
        question={'text':'出问题的是哪个项目？','why':'定位文件','example':'本地路径'}
        self.put(A,'.intake.json',{'inputRevision':'one','title':'排查问题','question':question});self.backend.poll()
        self.assertFalse(self.backend.expanded);self.assertEqual(self.backend.pendingQuestions,1)
        self.assertEqual(self.backend.islandNotice['kind'],'question')
        self.backend.openNotice()
        self.assertEqual(self.backend.currentPage,'details');self.assertEqual(self.backend.detail['question'],question)
        self.backend.collapse();self.backend.poll();self.assertFalse(self.backend.noticeActive)
        self.put(A,'.input.json',{'revision':'two','original':'项目路径已在 Codex 提供'});self.backend.poll()
        self.assertEqual(self.backend.detail['questionId'],'');self.assertEqual(self.backend.pendingQuestions,0)
        self.assertEqual(self.backend.detail['capsuleStatus'],'已收到')

    def test_qml_uses_codex_answers_and_shows_updated_summary(self):
        self.chat(A,'排查代码问题')
        question={'text':'出问题的是哪个项目或代码文件？','why':'找到文件才能检查','example':'项目路径'}
        self.put(A,'.intake.json',{'inputRevision':'one','title':'排查代码问题','question':question,'summary':'检查代码；项目待确认'})
        self.backend.poll();self.backend.selectChat(A);view=make_view(self.backend)
        self.addCleanup(lambda:view.setSource(QUrl()));self.addCleanup(view.hide)
        view.resize(388,542);view.show();QTest.qWait(80)
        root=view.rootObject()
        self.assertIsNone(root.findChild(QObject,'answerEditor'))
        self.assertIsNone(root.findChild(QObject,'sendAnswerButton'))
        self.assertFalse(hasattr(self.backend,'submitAnswer'));self.assertFalse(hasattr(self.backend,'saveAnswer'))
        self.assertIn('Codex',root.findChild(QObject,'answerInCodexHint').property('text'))
        self.assertEqual(root.findChild(QObject,'currentQuestionText').property('text'),question['text'])
        self.put(A,'.input.json',{'revision':'two','original':'项目是当前工作区'})
        self.backend.poll();self.assertTrue(self.backend.detail['stale'])
        summary='检查当前工作区代码，保留原有接口；验收：修复后的检查通过。'
        self.put(A,'.intake.json',{'inputRevision':'two','title':'排查代码问题','question':None,
                  'summary':summary,'facts':['项目：当前工作区','保留原有接口']})
        self.backend.poll();QTest.qWait(30)
        self.assertEqual(root.findChild(QObject,'summaryText').property('text'),summary)
        self.assertEqual(self.backend.pendingQuestions,0);self.assertTrue(self.backend.detail['canCopy'])
        self.assertFalse(list(self.folder.glob('*.answer*.json')))

    def test_input_receipt_clears_old_progress_without_opening_island(self):
        self.chat(A,'已有任务');self.backend.poll()
        self.put(A,'.json',{'status':'done','stages':[{'name':'旧任务完成','status':'done'}],
                            'blocker':'旧卡点','inputRevision':'one'})
        self.backend.poll();self.backend.dismissNotice()
        self.put(A,'.input.json',{'revision':'two','original':'新的需求','receivedAt':time.time()})
        self.backend.poll()
        row=self.backend.detail
        self.assertEqual(row['capsuleStatus'],'已收到');self.assertEqual(row['state'],'pending')
        self.assertEqual(row['stages'],[]);self.assertEqual(row['blocker'],'')
        self.assertFalse(self.backend.expanded);self.assertFalse(self.backend.noticeActive)
        self.put(A,'.intake.json',{'inputRevision':'two','title':'新任务','summary':'新理解','question':None})
        self.backend.poll();self.assertEqual(self.backend.detail['stages'],[])

    def test_file_watcher_displays_receipt_without_periodic_polling(self):
        self.backend.timer.stop()
        view=make_view(self.backend);self.addCleanup(lambda:view.setSource(QUrl()));self.addCleanup(view.hide)
        view.show();QTest.qWait(30)
        start=time.perf_counter()
        answer_bridge.write(self.folder/(A+'.input.json'),{'revision':'one','original':'实时消息','receivedAt':time.time()})
        while self.backend.detail.get('capsuleStatus')!='已收到' and time.perf_counter()-start<2:QTest.qWait(10)
        self.assertEqual(self.backend.detail['capsuleStatus'],'已收到')
        status=view.rootObject().findChild(QObject,'capsuleStatus')
        self.assertEqual(status.property('text'),'已收到')
        self.assertFalse(self.backend.expanded)

    def test_waiting_label_requires_actual_question_or_missing_material(self):
        self.chat(A,'状态检查')
        self.put(A,'.json',{'status':'waiting','blocker':'Windows 窗口资源不足','stages':[]})
        self.backend.poll()
        self.assertEqual(self.backend.detail['capsuleStatus'],'受阻')
        self.assertEqual(self.backend.detail['status'],'执行受阻')
        self.put(A,'.intake.json',{'inputRevision':'one','title':'状态检查','needs':['错误日志']})
        self.backend.poll();self.assertEqual(self.backend.detail['capsuleStatus'],'待补充')
        self.put(A,'.intake.json',{'inputRevision':'one','title':'状态检查','question':{'text':'哪种格式？','why':'确定输出'}})
        self.backend.poll();self.assertEqual(self.backend.detail['capsuleStatus'],'待答')
        self.put(A,'.intake.json',{'inputRevision':'one','title':'状态检查','question':None})
        self.backend.poll();self.assertEqual(self.backend.detail['capsuleStatus'],'受阻')
        self.put(A,'.json',{'status':'done','blocker':'','stages':[]})
        self.backend.poll();self.assertEqual(self.backend.detail['capsuleStatus'],'完成')
        self.assertEqual(self.backend.detail['status'],'已完成')

    def test_legacy_answer_receipts_do_not_override_codex_question(self):
        self.chat(A,'补问')
        q={'text':'导出范围？','why':'决定范围'};qid=answer_bridge.question_id(A,'one',q)
        self.put(A,'.intake.json',{'inputRevision':'one','title':'补问','question':q,
                 'timing':{'receivedAt':100,'firstGuidanceAt':102}})
        answer_bridge.submit(self.folder,A,qid,'旧版回答')
        prepared=answer_bridge.wait(self.folder,A,qid,0,True)
        answer_bridge.receipt(self.folder,A,qid,prepared['answerId'],'resumed')
        self.backend.poll();self.assertEqual(self.backend.detail['capsuleStatus'],'待答')
        self.assertEqual(self.backend.detail['status'],'等待在 Codex 回答')
        self.assertEqual(self.backend.detail['timing']['firstGuidanceMs'],2000)
        self.assertNotIn('恢复执行',self.backend.detail['timingText'])
        self.assertNotIn('answer',self.backend.detail)
        self.put(A,'.input.json',{'revision':'two','original':'新要求'})
        self.backend.poll();self.assertEqual(self.backend.detail['timing'],{})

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

    def test_expand_and_collapse_transition_frames(self):
        self.backend.motion=True
        view=make_view(self.backend)
        self.addCleanup(lambda:view.setSource(QUrl()));self.addCleanup(view.hide)
        view.resize(688,542);view.show();QTest.qWait(120)
        root=view.rootObject()
        panel=root.findChild(QObject,'conversationPanel')
        frames=[]
        def record():
            frames.append((root.property('reveal'),panel.width()))
        view.frameSwapped.connect(record)
        for target in (1,0):
            frames.clear()
            self.backend.toggleExpanded();QTest.qWait(300)
            self.assertTrue(any(0<amount<1 for amount,_ in frames),frames)
            self.assertEqual(root.property('reveal'),target)
            self.assertTrue(all(width==640 for _,width in frames))
        self.backend.toggleExpanded();QTest.qWait(45)
        interrupted=root.property('reveal')
        self.assertGreater(interrupted,0);self.assertLess(interrupted,1)
        self.backend.toggleExpanded()
        self.assertAlmostEqual(root.property('reveal'),interrupted,delta=.02)
        QTest.qWait(240);self.assertEqual(root.property('reveal'),0)

    def test_reduced_motion_toggles_immediately(self):
        self.backend.motion=False
        view=make_view(self.backend);self.addCleanup(lambda:view.setSource(QUrl()))
        for target in (1,0):
            self.backend.toggleExpanded()
            self.assertEqual(view.rootObject().property('reveal'),target)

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
        surface=view.geometry()
        panel_point=QPoint(view.width()//2,view.height()//2)
        own_bounds,_=api.bounds(int(view.winId()))
        screen_point=POINT(round(own_bounds[0]+panel_point.x()*dpr),round(own_bounds[1]+panel_point.y()*dpr))
        for _ in range(3):
            self.backend.showList();QTest.qWait(250)
            self.assertEqual(view.geometry(),surface)
            self.assertTrue(view.mask().contains(panel_point))
            self.assertEqual(api.u.WindowFromPoint(screen_point),int(view.winId()))
            self.backend.toggleExpanded();QTest.qWait(250)
            self.assertEqual(view.geometry(),surface)
            self.assertFalse(view.mask().contains(panel_point))
            self.assertEqual(api.u.WindowFromPoint(screen_point),target[0])
        api.active=False;controller.refresh();self.assertFalse(view.isVisible())
        api.active=True;controller.refresh();self.assertTrue(view.isVisible())
        host.showMinimized();QTest.qWait(80);controller.refresh();self.assertFalse(view.isVisible())
        host.showNormal();QTest.qWait(80);controller.refresh();self.assertTrue(view.isVisible())
        api.missing=True;controller.next_scan=0;controller.refresh();self.assertTrue(view.isVisible())
        controller.toggle_attachment();self.assertFalse(self.backend.attached)


if __name__=='__main__':unittest.main()

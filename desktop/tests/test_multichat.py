"""Exercise the actual native window against isolated chat files, without sending."""
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

DESKTOP=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(DESKTOP))
from desktop_app import Companion
spec=importlib.util.spec_from_file_location('multichat_state',DESKTOP.parent/'plugins/codex-task-intake/hooks/desktop_state.py')
state=importlib.util.module_from_spec(spec);spec.loader.exec_module(state)
A='11111111-1111-4111-8111-111111111111'
B='22222222-2222-4222-8222-222222222222'
C='33333333-3333-4333-8333-333333333333'


class MultiChatTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.folder=Path(self.temp.name)
        self.clock=1700000000000000000
        self.app=None

    def open(self,session=None,follow=True):
        self.app=Companion(session,self.folder,follow_latest=follow,preferences_path=self.folder/'desktop-view.json')
        self.addCleanup(self.app.close)
        self.app.withdraw();self.app.update()

    def put(self,session,suffix,value):
        path=self.folder/(session+suffix)
        path.write_text(json.dumps(value,ensure_ascii=False),encoding='utf-8')
        self.clock+=1000000000;os.utime(path,ns=(self.clock,self.clock))

    def chat(self,session,title):
        state.capture_input(self.folder,session,title+'原话')
        path=self.folder/(session+'.input.json')
        self.clock+=1000000000;os.utime(path,ns=(self.clock,self.clock))
        incoming=json.loads(path.read_text(encoding='utf-8'))
        return state.update(self.folder,session,{'inputRevision':incoming['revision'],'title':title,
            'summary':title+'整理','question':None,'executionPrompt':'## 目标\n'+title+'执行要求'})

    def refresh(self):
        self.app.refresh_now();self.app.update()

    def test_follows_new_human_input_not_background_progress(self):
        self.chat(A,'聊天甲');self.chat(B,'聊天乙');self.open(A)
        self.assertEqual(self.app.session,B)
        self.put(A,'.json',{'action':'后台完成','status':'done','stages':[]});self.refresh()
        self.assertEqual(self.app.session,B)
        self.chat(A,'聊天甲的新要求');self.refresh()
        self.assertEqual(self.app.session,A)
        self.assertEqual(self.app.board['title'],'聊天甲的新要求')
        self.assertEqual(len(self.app.chat_choices),2)

    def test_manual_choice_is_pinned_until_follow_is_enabled(self):
        self.chat(A,'聊天甲');self.chat(B,'聊天乙');self.open()
        index=next(i for i,(key,_) in enumerate(self.app.chat_choices) if key==A)
        self.app.chat_picker.current(index);self.app.choose_chat();self.app.update()
        self.assertFalse(self.app.follow_latest.get())
        self.chat(B,'聊天乙追加');self.chat(C,'新聊天丙');self.refresh()
        self.assertEqual(self.app.session,A)
        saved=json.loads((self.folder/'desktop-view.json').read_text())
        self.assertEqual(saved,{'session':A,'followLatest':False})
        self.app.follow_button.invoke();self.app.update()
        self.assertEqual(self.app.session,C)
        self.assertIn('跟随最近发言',self.app.updated.cget('text'))

    def test_bad_selected_chat_never_displays_previous_chat(self):
        self.chat(A,'聊天甲');self.chat(B,'聊天乙');self.open(A,False)
        self.assertEqual(self.app.board['title'],'聊天甲')
        (self.folder/(B+'.intake.json')).write_text('{broken',encoding='utf-8')
        self.app.select_chat(B);self.app.update()
        self.assertTrue(self.app.read_error)
        self.assertEqual(self.app.board,{})
        self.assertEqual(self.app.incoming,{})
        self.assertEqual(self.app.delivery,{})
        self.assertEqual(self.app.copy_button.cget('state'),'disabled')
        self.chat(B,'聊天乙恢复');self.refresh()
        self.assertFalse(self.app.read_error)
        self.assertEqual(self.app.board['title'],'聊天乙恢复')

    def test_empty_install_discovers_first_chat_and_skips_bad_filenames(self):
        self.open()
        self.assertIsNone(self.app.session)
        self.assertEqual(self.app.chat_choices,[])
        (self.folder/'not-a-chat.input.json').write_text('{}',encoding='utf-8')
        self.chat(A,'首个聊天');self.refresh()
        self.assertEqual(self.app.session,A)
        self.assertEqual(len(self.app.chat_choices),1)

    def test_same_title_and_short_id_are_still_distinguishable(self):
        sibling='11111111-2222-4222-8222-222222222222'
        self.chat(A,'同名任务');self.chat(sibling,'同名任务');self.open()
        labels=[label for _,label in self.app.chat_choices]
        self.assertEqual(len(set(labels)),2)
        index=next(i for i,(key,_) in enumerate(self.app.chat_choices) if key==A)
        self.app.chat_picker.current(index);self.app.choose_chat()
        self.assertEqual(self.app.session,A)

    def test_view_selection_cannot_redirect_or_acknowledge_other_chat_delivery(self):
        a=self.chat(A,'聊天甲');b=self.chat(B,'聊天乙');self.open()
        self.assertEqual(self.app.session,B)
        prepared=state.prepare_delivery(self.folder,A,a['draftId'])
        self.assertEqual(prepared['threadId'],A)
        self.assertIn('聊天甲执行要求',prepared['prompt'])
        self.assertNotIn('聊天乙执行要求',prepared['prompt'])
        state.prepare_delivery(self.folder,B,b['draftId'])
        with self.assertRaises(ValueError):state.delivery_receipt(self.folder,B,a['draftId'],'received')
        state.delivery_receipt(self.folder,A,a['draftId'],'sent');self.refresh()
        self.assertEqual(self.app.session,B)
        self.assertEqual(self.app.delivery['status'],'prepared')
        self.app.select_chat(A);self.app.update()
        self.assertEqual(self.app.delivery['status'],'sent')


if __name__=='__main__':unittest.main()

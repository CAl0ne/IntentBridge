"""Check truthful response timing, shortened handoff and stale-input protection."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

HOOKS=Path(__file__).resolve().parents[1]/'plugins/codex-task-intake/hooks'

def module(name):
    spec=importlib.util.spec_from_file_location(name,HOOKS/(name+'.py'))
    result=importlib.util.module_from_spec(spec);spec.loader.exec_module(result)
    return result

state=module('desktop_state');answers=module('answer_bridge');progress=module('progress')
A='11111111-1111-4111-8111-111111111111'


class ResponseTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.root=Path(temp.name)
        with patch.object(state.time,'time',return_value=100):state.capture_input(self.root,A,'导出数据')
        self.revision=json.loads((self.root/(A+'.input.json')).read_text(encoding='utf-8'))['revision']
        self.data={'inputRevision':self.revision,'title':'导出数据','summary':'确认导出范围','question':None}

    def test_first_guidance_is_not_acknowledgement_and_never_restarts(self):
        with patch.object(state.time,'time',return_value=101):state.update(self.root,A,self.data)
        self.assertNotIn('firstGuidanceMs',state.metrics(self.root,A))
        with patch.object(state.time,'time',return_value=102):
            state.update(self.root,A,{**self.data,'question':{'text':'导出哪些记录？','why':'决定范围'}})
        self.assertEqual(state.metrics(self.root,A)['firstGuidanceMs'],2000)
        with patch.object(state.time,'time',return_value=104):
            state.update(self.root,A,{**self.data,'executionPrompt':'## 目标\n导出当前筛选结果'})
        self.assertEqual(state.metrics(self.root,A)['firstGuidanceMs'],2000)
        state.capture_input(self.root,A,'改为全部数据')
        self.assertNotIn('firstGuidanceMs',state.metrics(self.root,A))

    def test_offline_answer_prepare_and_explicit_resume_are_separate_events(self):
        board=state.update(self.root,A,{**self.data,'question':{'text':'导出哪些记录？','why':'决定范围'}})
        qid=board['lastQuestionId']
        with patch.object(answers.time,'time',return_value=200):aid=answers.submit(self.root,A,qid,'当前筛选结果')
        result=answers.wait(self.root,A,qid,0,True)
        self.assertEqual(result['status'],'prepared');self.assertEqual(result['threadId'],A)
        self.assertNotIn('answerReceivedMs',state.metrics(self.root,A))
        with patch.object(answers.time,'time',return_value=201):answers.receipt(self.root,A,qid,aid,'sent')
        self.assertNotIn('answerResumedMs',state.metrics(self.root,A))
        with patch.object(answers.time,'time',return_value=202):answers.receipt(self.root,A,qid,aid,'received')
        with patch.object(answers.time,'time',return_value=204):answers.receipt(self.root,A,qid,aid,'resumed')
        state.update(self.root,A,{**self.data,'executionPrompt':'## 目标\n导出当前筛选结果'})
        measured=state.metrics(self.root,A)
        self.assertEqual(measured['answerReceivedMs'],2000);self.assertEqual(measured['answerResumedMs'],4000)
        with patch.object(answers.time,'time',return_value=210):answers.receipt(self.root,A,qid,aid,'resumed')
        self.assertEqual(state.metrics(self.root,A)['answerResumedMs'],4000)
        state.capture_input(self.root,A,'取消导出')
        with self.assertRaises(ValueError):answers.receipt(self.root,A,qid,aid,'resumed')

    def test_combined_cli_roundtrip_preserves_unicode_and_one_send(self):
        file=self.root/'draft.json'
        prompt='## 目标\n只导出当前筛选结果。路径 C:\\项目\\导出；原文 $(literal) <tag>。'
        file.write_text(json.dumps({**self.data,'executionPrompt':prompt},ensure_ascii=False),encoding='utf-8')
        cmd=[sys.executable,'-I',str(HOOKS/'desktop_state.py'),'update','--session',A,
             '--file',str(file),'--data-dir',str(self.root),'--prepare']
        result=subprocess.run(cmd,capture_output=True,timeout=10)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertTrue(result.stdout.isascii())
        prepared=json.loads(result.stdout.decode('utf-8'))
        self.assertEqual(json.loads(result.stdout.decode('gbk')),prepared)
        self.assertIn(prompt,prepared['prompt']);self.assertEqual(prepared['status'],'prepared')
        self.assertNotEqual(subprocess.run(cmd,capture_output=True,timeout=10).returncode,0)

    def test_answer_cli_encoding_preserves_chinese_paths_and_special_characters(self):
        board=state.update(self.root,A,{**self.data,'question':{'text':'路径是什么？','why':'定位文件'}})
        text='C:\\项目\\中文 😀 & <tag> $(literal)\n第二行原文'
        qid=board['lastQuestionId'];answers.submit(self.root,A,qid,text)
        result=subprocess.run([sys.executable,'-I',str(HOOKS/'answer_bridge.py'),'wait','--prepare',
                               '--session',A,'--question',qid,'--timeout','0','--data-dir',str(self.root)],
                              capture_output=True,timeout=10)
        self.assertEqual(result.returncode,0,result.stderr);self.assertTrue(result.stdout.isascii())
        prepared=json.loads(result.stdout.decode('gbk'))
        self.assertEqual(prepared['status'],'prepared');self.assertIn(text,prepared['prompt'])

    def test_old_progress_and_old_offline_answer_are_rejected(self):
        board=state.update(self.root,A,{**self.data,'question':{'text':'哪种格式？','why':'决定实现'}})
        qid=board['lastQuestionId'];answers.submit(self.root,A,qid,'CSV')
        state.capture_input(self.root,A,'新的任务')
        with self.assertRaises(ValueError):answers.wait(self.root,A,qid,0,True)
        with self.assertRaises(ValueError):progress.update(self.root,A,{
            'inputRevision':self.revision,'title':'旧进度','action':'旧动作','blocker':'',
            'stages':[{'name':'完成','status':'done'}]},desktop=True)


if __name__=='__main__':unittest.main()

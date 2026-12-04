import concurrent.futures
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest

SCRIPT=Path(__file__).resolve().parents[1]/'plugins/codex-task-intake/hooks/answer_bridge.py'
spec=importlib.util.spec_from_file_location('answers',SCRIPT)
bridge=importlib.util.module_from_spec(spec);spec.loader.exec_module(bridge)
A='11111111-1111-4111-8111-111111111111';B='22222222-2222-4222-8222-222222222222'


class AnswerTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)
        self.publish(A);self.publish(B)
        self.question=bridge.current_question(self.root,A)['questionId']

    def publish(self,sid,revision='one',text='出问题的是哪个项目或代码文件？'):
        bridge.write(self.root/(sid+'.input.json'),{'revision':revision,'original':'代码好像出问题了'})
        bridge.write(self.root/(sid+'.intake.json'),{'inputRevision':revision,'title':'排查代码问题','question':{'text':text,'why':'先定位可检查的文件','example':'填写本地项目路径'}})

    def connect(self,sid=A,question=None):
        bridge.write(self.root/(sid+'.answer-listener.json'),{'questionId':question or self.question,'expires':time.time()+5})

    def test_disconnected_queues_locally_and_resumes_after_connecting(self):
        bridge.save(self.root,A,self.question,'D:\\project')
        identity=bridge.submit(self.root,A,self.question,'D:\\project')
        value=bridge.record(self.root,A,self.question)
        self.assertEqual(value['text'],'D:\\project');self.assertEqual(value['status'],'queued')
        self.assertFalse(bridge.display(self.root,A,self.question)['connected'])
        self.assertIn('本地',bridge.display(self.root,A,self.question)['message'])
        result=bridge.wait(self.root,A,self.question,0,True)
        self.assertEqual(result['status'],'prepared');self.assertEqual(result['answerId'],identity)
        self.assertEqual(bridge.record(self.root,A,self.question)['status'],'prepared')
        with self.assertRaises(ValueError):bridge.prepare(self.root,A,self.question)

    def test_wait_submission_handoff_and_receipts(self):
        with concurrent.futures.ThreadPoolExecutor() as pool:
            task=pool.submit(bridge.wait,self.root,A,self.question,3)
            end=time.monotonic()+2
            while not bridge.listening(self.root,A,self.question) and time.monotonic()<end:time.sleep(.02)
            bridge.save(self.root,A,self.question,'D:\\项目\\A&B <example>')
            identity=bridge.submit(self.root,A,self.question,'D:\\项目\\A&B <example>')
            result=task.result(timeout=4)
        self.assertEqual(result['status'],'queued');self.assertEqual(result['answerId'],identity)
        self.assertFalse(bridge.listening(self.root,A,self.question))
        prepared=bridge.prepare(self.root,A,self.question)
        self.assertEqual(prepared['threadId'],A);self.assertIn('D:\\项目\\A&B <example>',prepared['prompt'])
        self.assertEqual(bridge.record(self.root,A,self.question)['status'],'prepared')
        with self.assertRaises(ValueError):bridge.prepare(self.root,A,self.question)
        bridge.receipt(self.root,A,self.question,identity,'sent');bridge.receipt(self.root,A,self.question,identity,'received')
        self.assertEqual(bridge.display(self.root,A,self.question)['status'],'received')

    def test_chat_and_revision_binding(self):
        self.connect();bridge.submit(self.root,A,self.question,'answer A')
        with self.assertRaises(ValueError):bridge.prepare(self.root,B,self.question)
        self.publish(A,'two')
        with self.assertRaisesRegex(ValueError,'问题已更新'):bridge.prepare(self.root,A,self.question)
        newer=bridge.current_question(self.root,A)['questionId']
        self.assertNotEqual(newer,self.question);self.assertEqual(bridge.record(self.root,A,newer),{})
        self.assertEqual(bridge.record(self.root,A,self.question)['text'],'answer A')

    def test_concurrent_submit_and_ambiguous_receipt_do_not_resend(self):
        self.connect()
        def submit(_):
            try:return bridge.submit(self.root,A,self.question,'one answer')
            except ValueError:return None
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:ids=[x for x in pool.map(submit,range(4)) if x]
        self.assertEqual(len(ids),1)
        bridge.prepare(self.root,A,self.question);bridge.receipt(self.root,A,self.question,ids[0],'uncertain')
        with self.assertRaises(ValueError):bridge.submit(self.root,A,self.question,'new answer')
        with self.assertRaises(ValueError):bridge.prepare(self.root,A,self.question)

    def test_interrupted_wait_releases_process_lock(self):
        process=subprocess.Popen([sys.executable,'-I',str(SCRIPT),'wait','--session',A,'--timeout','10','--data-dir',str(self.root)],stdout=subprocess.PIPE)
        self.addCleanup(lambda:process.poll() is None and process.kill())
        end=time.monotonic()+3
        while not bridge.listening(self.root,A,self.question) and time.monotonic()<end:time.sleep(.02)
        self.assertTrue(bridge.listening(self.root,A,self.question))
        process.terminate();process.communicate(timeout=3)
        self.assertEqual(bridge.wait(self.root,A,self.question,0)['status'],'waiting')
        self.assertFalse(bridge.listening(self.root,A,self.question))

    def test_bad_record_and_stale_question_rejected(self):
        self.connect();bridge.submit(self.root,A,self.question,'answer')
        file=bridge.answer_path(self.root,A,self.question);record=bridge.read(file);record['text']='tampered';bridge.write(file,record)
        with self.assertRaisesRegex(ValueError,'回答内容已变化'):bridge.prepare(self.root,A,self.question)
        with self.assertRaises(ValueError):bridge.answer_path(self.root,A,'../../other')
        self.publish(A,text='新的不同问题')
        with self.assertRaises(ValueError):bridge.save(self.root,A,self.question,'old response')


if __name__=='__main__':unittest.main()

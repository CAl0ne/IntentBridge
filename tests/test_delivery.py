"""No model calls: check stale drafts, one-shot delivery and truthful receipts."""
import concurrent.futures
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

PACKAGE = Path(__file__).resolve().parents[1]
SCRIPT = PACKAGE/'plugins/codex-task-intake/hooks/desktop_state.py'
spec = importlib.util.spec_from_file_location('delivery_state', SCRIPT)
state = importlib.util.module_from_spec(spec);spec.loader.exec_module(state)
A = '77777777-7777-4777-8777-777777777777'
B = '88888888-8888-4888-8888-888888888888'


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        state.capture_input(self.root,A,'做一个导出功能')
        self.revision = self.read(A,'.input.json')['revision']
        self.data = {'inputRevision':self.revision,'title':'导出功能','summary':'导出当前筛选结果',
                     'facts':['导出当前筛选结果'],'acceptance':['导出文件只包含筛选后的记录'],
                     'question':None,'executionPrompt':'## 目标\n导出当前筛选结果。\n## 约束\n保留 API.ts 和 C:\\项目\\export.py；$(not-a-command) 作为原文。'}

    def read(self,session,suffix):
        return json.loads((self.root/(session+suffix)).read_text(encoding='utf-8'))

    def ready(self,**changes):
        return state.update(self.root,A,{**self.data,**changes})

    def test_question_and_material_gap_prevent_handoff(self):
        for changes in [{'question':{'text':'导出哪种格式？','why':'确定输出格式'}}, {'needs':['样例数据']}, {'executionPrompt':' '}]:
            board=self.ready(**changes)
            with self.assertRaises(ValueError):state.prepare_delivery(self.root,A,board['draftId'])
            self.assertFalse((self.root/(A+'.delivery.json')).exists())

    def test_new_input_invalidates_ready_draft(self):
        board=self.ready();state.capture_input(self.root,A,'只导出 CSV，不要 Excel')
        with self.assertRaisesRegex(ValueError,'New input'):state.prepare_delivery(self.root,A,board['draftId'])
        with self.assertRaisesRegex(ValueError,'New input'):self.ready()

    def test_changes_to_prompt_or_constraints_invalidate_old_draft_id(self):
        first=self.ready();second=self.ready(facts=['导出全部数据'])
        self.assertNotEqual(first['draftId'],second['draftId'])
        with self.assertRaisesRegex(ValueError,'Draft changed'):state.prepare_delivery(self.root,A,first['draftId'])
        second['executionPrompt']='changed outside update'
        state.atomic_write(self.root/(A+'.intake.json'),second)
        with self.assertRaisesRegex(ValueError,'Draft changed'):state.prepare_delivery(self.root,A,second['draftId'])

    def test_prepare_does_not_claim_sent_and_preserves_literal_prompt(self):
        board=self.ready();result=state.prepare_delivery(self.root,A,board['draftId'])
        self.assertEqual(result['threadId'],A)
        self.assertEqual(self.read(A,'.delivery.json')['status'],'prepared')
        self.assertIn(self.data['executionPrompt'],result['prompt'])
        self.assertIn(board['draftId'],result['prompt'])
        self.assertEqual(self.read(A,'.input.json')['original'],'做一个导出功能')
        self.assertFalse((self.root/(B+'.delivery.json')).exists())

    def test_same_input_cannot_send_twice_even_if_draft_changes_or_failure(self):
        board=self.ready();state.prepare_delivery(self.root,A,board['draftId'])
        state.delivery_receipt(self.root,A,board['draftId'],'uncertain','接口超时')
        for changed in [False,True]:
            draft=self.ready(executionPrompt='## 目标\n重新排版的同一要求') if changed else board
            with self.assertRaisesRegex(ValueError,'already has a delivery attempt'):
                state.prepare_delivery(self.root,A,draft['draftId'])

    def test_parallel_preparations_reserve_only_once(self):
        board=self.ready()
        def attempt(_):
            try:state.prepare_delivery(self.root,A,board['draftId']);return True
            except ValueError:return False
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            self.assertEqual(sum(pool.map(attempt,range(4))),1)

    def test_receipts_are_monotonic_and_cannot_overwrite_new_delivery(self):
        board=self.ready();state.prepare_delivery(self.root,A,board['draftId'])
        state.delivery_receipt(self.root,A,board['draftId'],'sent')
        state.delivery_receipt(self.root,A,board['draftId'],'received',received_prompt=self.read(A,'.delivery.json')['prompt'])
        with self.assertRaises(ValueError):state.delivery_receipt(self.root,A,board['draftId'],'sent')
        state.capture_input(self.root,A,'改为 CSV')
        self.data['inputRevision']=self.read(A,'.input.json')['revision']
        newer=self.ready();state.prepare_delivery(self.root,A,newer['draftId'])
        with self.assertRaises(ValueError):state.delivery_receipt(self.root,A,board['draftId'],'received')
        self.assertEqual(self.read(A,'.delivery.json')['draftId'],newer['draftId'])

    def test_stale_lock_and_corrupt_receipt_do_not_silently_retry(self):
        board=self.ready();lock=self.root/(A+'.delivery.lock');lock.mkdir()
        with self.assertRaises(ValueError):state.prepare_delivery(self.root,A,board['draftId'])
        lock.rmdir();(self.root/(A+'.delivery.json')).write_text('{broken',encoding='utf-8')
        with self.assertRaises(ValueError):state.prepare_delivery(self.root,A,board['draftId'])
        self.assertFalse(lock.exists())

    def test_garbled_received_message_is_not_acknowledged(self):
        board=self.ready();prepared=state.prepare_delivery(self.root,A,board['draftId'])
        state.delivery_receipt(self.root,A,board['draftId'],'sent')
        for body in [None,prepared['prompt'].replace('需求','\ufffd\ufffd'),prepared['prompt']+' changed']:
            with self.assertRaisesRegex(ValueError,'Received message differs'):
                state.delivery_receipt(self.root,A,board['draftId'],'received',received_prompt=body)
            self.assertEqual(self.read(A,'.delivery.json')['status'],'sent')
        state.delivery_receipt(self.root,A,board['draftId'],'received',received_prompt=prepared['prompt'])
        self.assertTrue(self.read(A,'.delivery.json')['receiptContentVerified'])

    def test_cli_update_prepare_and_receipt(self):
        script=self.root/'desktop_state.py';shutil.copy2(SCRIPT,script)
        shutil.copy2(SCRIPT.with_name('answer_bridge.py'),self.root/'answer_bridge.py')
        folder=self.root/'progress-data';folder.mkdir()
        shutil.copy2(self.root/(A+'.input.json'),folder/(A+'.input.json'))
        request=self.root/'draft.json';request.write_text(json.dumps(self.data,ensure_ascii=False),encoding='utf-8')
        def call(*args):
            p=subprocess.run([sys.executable,'-I',str(script),*args],capture_output=True,text=True,encoding='utf-8',timeout=5)
            self.assertEqual(p.returncode,0,p.stderr);return json.loads(p.stdout)
        board=call('update','--session',A,'--file',str(request))
        prepared=call('prepare','--session',A,'--draft',board['draftId'])
        self.assertEqual(prepared['status'],'prepared')
        self.assertIn(self.data['executionPrompt'],prepared['prompt'])
        receipt=call('receipt','--session',A,'--draft',board['draftId'],'--status','sent')
        self.assertEqual(receipt['status'],'sent')


if __name__=='__main__':unittest.main()

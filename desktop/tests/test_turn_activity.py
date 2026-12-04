import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from turn_activity import TurnActivity


class ActivityTests(unittest.TestCase):
    def test_receipt_execution_question_reply_and_replacement(self):
        session = '11111111-1111-4111-8111-111111111111'
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            folder = home/'sessions'
            folder.mkdir()
            log = folder/('rollout-test-'+session+'.jsonl')
            log.touch()
            db = sqlite3.connect(home/'state_5.sqlite')
            db.execute('CREATE TABLE threads (id TEXT,rollout_path TEXT)')
            db.execute('INSERT INTO threads VALUES (?,?)',(session,str(log)))
            db.commit()
            db.close()
            watch = TurnActivity(home)
            receipt = {'original':'继续','receivedAt':1704067200,'revision':'first'}

            def emit(payload):
                record={'timestamp':'2024-01-01T00:00:01.000Z','type':'event_msg','payload':payload}
                with log.open('a',encoding='utf-8') as stream:
                    stream.write(json.dumps(record,separators=(',',':'))+'\n')
                return watch.read(session,receipt)

            def item(**data):
                return emit({'type':'item_completed','item':data})

            self.assertEqual(item(type='UserMessage',content=[{'text':'继续'}]),{})
            action=item(type='CommandExecution',exit_code=0,parsed_cmd=[{'type':'read','name':'README.md'}])
            self.assertEqual(action['state'],'running')
            self.assertIn('README.md',action['action'])
            waiting=item(type='AgentMessage',questions=[{'title':'检查哪一项？'}])
            self.assertEqual(waiting['question'],'检查哪一项？')
            self.assertEqual(emit({'type':'task_complete'})['state'],'waiting')
            self.assertEqual(item(type='UserMessage',content=[{'text':'<send_user_message_question_reply>…'}])['state'],'running')
            self.assertEqual(emit({'type':'task_complete'})['state'],'ended')
            receipt.update(original='另一轮',revision='second')
            self.assertEqual(watch.read(session,receipt),{})


if __name__=='__main__':
    unittest.main()

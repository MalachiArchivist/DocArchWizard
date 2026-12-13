import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock
from docarchwizard.agent_core import Agent, AgentConfig, LocalModel, context_for, MAX_RESPONSE
from docarchwizard.agent_history import AgentHistory
from docarchwizard.store import Ledger
from docarchwizard.knowledge import Knowledge

class FakeProvider:
    def respond(self,messages):
        self.messages=messages
        return 'Advisory reply'

class AgentTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.ledger=Ledger(self.tmp.name)
    def test_reply_and_context(self):
        provider=FakeProvider(); a=Agent(self.ledger,provider)
        self.assertEqual(a.ask('Explain QA/QC',history=[{'role':'user','context':'other','message':'private unrelated text'}]),'Advisory reply')
        self.assertNotIn('private unrelated text',str(provider.messages))
        self.assertEqual(provider.messages[0]['role'],'system')
        self.assertEqual(json.loads(provider.messages[-1]['content'])['question'],'Explain QA/QC')
    def test_history_migration_and_provenance(self):
        from contextlib import closing
        with closing(self.ledger.connect()) as c,c:
            c.execute('CREATE TABLE agent_messages(id INTEGER PRIMARY KEY, created TEXT NOT NULL, context TEXT NOT NULL, message TEXT NOT NULL)')
            c.execute("INSERT INTO agent_messages VALUES(1,'old','general','hello')")
        h=AgentHistory(self.ledger); h.message('reply','general','assistant','test-model')
        self.assertEqual([(r['role'],r['model']) for r in h.messages()],[('user',''),('assistant','test-model')])
        self.assertEqual(len(AgentHistory(self.ledger).messages()),2)
    def test_bad_config(self):
        for name in ('','http://remote host','../bad'):
            with self.assertRaises(ValueError): AgentConfig(name)
        with self.assertRaises(ValueError): AgentConfig('test',0)
    def test_loopback_transport(self):
        with patch('docarchwizard.agent_core.http.client.HTTPConnection') as factory:
            conn=factory.return_value; response=conn.getresponse.return_value; response.status=200; response.read.return_value=b'{"message":{"content":"hello"}}'
            self.assertEqual(LocalModel(AgentConfig('test')).respond([{'role':'user','content':'hi'}]),'hello')
            factory.assert_called_once_with('127.0.0.1',11434,timeout=45)
            self.assertEqual(conn.request.call_args.args[:2],('POST','/api/chat')); conn.close.assert_called_once()
    def test_provider_errors(self):
        with patch('docarchwizard.agent_core.http.client.HTTPConnection') as factory:
            conn=factory.return_value; response=conn.getresponse.return_value; response.status=302
            with self.assertRaises(RuntimeError): LocalModel(AgentConfig('test')).respond([])
            response.status=200; response.read.return_value=b'x'*(MAX_RESPONSE+1)
            with self.assertRaises(ValueError): LocalModel(AgentConfig('test')).respond([])
    def test_no_unapproved_context(self):
        self.assertEqual(context_for(self.ledger,'phone','general'),[])
        with self.assertRaises(ValueError): context_for(self.ledger,'phone','audit 999: phone')

    def test_fresh_sessions_and_persistent_advisory_memory(self):
        from docarchwizard.agent_memory import save_note, retrieve
        h=AgentHistory(self.ledger); first=h.new_session(); second=h.new_session()
        h.message('old conversation',session=first)
        self.assertEqual(h.messages(second),[])
        h.message('new conversation',session=second)
        self.assertEqual([r['message'] for r in h.messages(first)],['old conversation'])
        self.assertEqual(len(h.sessions()),2)
        path=save_note(self.ledger.root,'Analytical COC phone preference is optional.')
        self.assertTrue(path.is_file())
        self.assertEqual(retrieve(self.ledger.root,'unrelated weather'),[])
        provider=FakeProvider(); Agent(self.ledger,provider).ask('Analytical COC phone preference?',history=h.messages(second))
        self.assertIn('Analytical COC phone preference is optional.',str(provider.messages))
        self.assertNotIn('old conversation',str(provider.messages))
        self.assertEqual(len(AgentHistory(self.ledger).messages(first)),1)

    def test_memory_bounded_and_not_rules(self):
        from docarchwizard.agent_memory import save_note, retrieve, folder
        with self.assertRaises(ValueError): save_note(self.ledger.root,'x'*8193)
        (folder(self.ledger.root)/'oversized.txt').write_text('phone '*2000)
        self.assertEqual(retrieve(self.ledger.root,'phone'),[])
        save_note(self.ledger.root,'Phone exception advisory only')
        self.assertEqual(context_for(self.ledger,'phone','general'),[])
        self.assertEqual(len(retrieve(self.ledger.root,'phone')),1)

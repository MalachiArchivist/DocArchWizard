import tempfile
import unittest
import json
from docarchwizard.store import Ledger
from docarchwizard.agent_actions import ActionGateway
from docarchwizard.agent_core import Agent
from docarchwizard.operation_memory import latest_receipt
from docarchwizard.workflows import Workflows

class Model:
    def respond(self,messages):
        self.messages=messages
        return 'Model reply'

class OperationMemoryTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.ledger=Ledger(tmp.name); self.gateway=ActionGateway(self.ledger); self.model=Model(); self.agent=Agent(self.ledger,self.model)
        self.session='conversation-a'
    def execute(self,tool='load_and_audit_demos'):
        aid=self.gateway.propose({'tool':tool},session=self.session)
        self.gateway.execute(aid,'reviewer',confirmed=True)
        return aid
    def test_exact_followup(self):
        aid=self.execute(); answer=self.agent.ask('WERE therer any errors in the demos?',session=self.session)
        self.assertIn('3 non-matching findings',answer); self.assertIn('2026-12-11',answer); self.assertIn('uncertain',answer); self.assertIn('missing',answer); self.assertIn('not a new audit',answer)
        self.assertFalse(hasattr(self.model,'messages'))
        self.assertEqual(len(self.ledger.recent()),4)
    def test_model_context(self):
        aid=self.execute(); self.agent.ask('ITS ALIVE',session=self.session)
        payload=json.loads(self.model.messages[-1]['content']); self.assertEqual(payload['last_verified_operation']['request_id'],aid); self.assertEqual(len(payload['last_verified_operation']['records']),4)
    def test_session_isolation_and_explicit_history(self):
        aid=self.execute(); self.assertIsNone(latest_receipt(self.ledger,'conversation-b'))
        self.assertIn('3 non-matching findings',self.agent.ask(f'What were the results of operation #{aid}?',session='conversation-b'))
        self.assertIn('No completed operation',self.agent.ask('Results of operation #987?',session='conversation-b'))
    def test_pending_denied_not_completed(self):
        aid=self.gateway.propose({'tool':'load_and_audit_demos'},session=self.session); self.assertIsNone(latest_receipt(self.ledger,self.session)); self.gateway.deny(aid,'reviewer'); self.assertIsNone(latest_receipt(self.ledger,self.session))
    def test_tampered_receipt_evidence(self):
        self.execute(); job=Workflows(self.ledger).jobs('qa review')[0]; (self.ledger.evidence/job['digest']).write_text('tampered')
        result=self.agent.ask('Any errors?',session=self.session); self.assertIn('1 records have no verified audit result',result); self.assertNotIn(job['order_id'],result)
    def test_load_only_not_audit(self):
        self.execute('load_demo_batch'); answer=self.agent.ask('Any errors?',session=self.session); self.assertIn('0 have verified saved audit results',answer); self.assertNotIn('had no non-matching findings',answer)
    def test_current_report_and_new_actions_not_swallowed(self):
        self.execute(); self.assertIn('Work orders: 4',self.agent.ask('Analyze findings across the entire database',session=self.session)); self.assertIn('load_and_audit_demos',self.agent.ask('Load demos and run QA',session=self.session))

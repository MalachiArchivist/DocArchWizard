import json
import tempfile
import unittest
from contextlib import closing
from docarchwizard.store import Ledger
from docarchwizard.workflows import Workflows
from docarchwizard.agent_core import Agent
from docarchwizard.application_intelligence import snapshot, report, is_overview

class Provider:
    def respond(self, messages):
        self.messages=messages
        return 'Model advice'

class ApplicationTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.ledger=Ledger(tmp.name); self.workflow=Workflows(self.ledger)
    def test_exact_user_question_reads_actual_records(self):
        a=self.workflow.acquire('clean',historical=True); self.workflow.audit(a['id'])
        b=self.workflow.acquire('transcription error',historical=True); self.workflow.audit(b['id'])
        c=self.workflow.acquire('clean',historical=True)
        provider=Provider(); reply=Agent(self.ledger,provider).ask('Can you analyze the demo chain of custodies within the database?')
        self.assertIn('Work orders: 3',reply); self.assertIn('1 qa review',reply)
        self.assertIn(b['order_id'],reply); self.assertIn('2026-12-11',reply)
        self.assertIn('did not run a new audit',reply); self.assertFalse(hasattr(provider,'messages'))
        self.assertEqual(self.workflow.get(c['id'])['state'],'awaiting audit')
        self.assertEqual(len(self.ledger.recent()),2)
    def test_empty(self):
        self.assertIn('no saved records',report(snapshot(self.ledger)))
    def test_exact_record_context_and_action_path(self):
        a=self.workflow.acquire('clean'); b=self.workflow.acquire('clean')
        p=Provider(); agent=Agent(self.ledger,p)
        self.assertEqual(agent.ask('Please run an audit for '+a['order_id']), 'Model advice')
        payload=json.loads(p.messages[-1]['content'])['application_records']
        self.assertEqual([j['id'] for j in payload['jobs']],[a['id']])
        self.assertEqual(self.workflow.get(a['id'])['state'],'awaiting audit')
        self.assertNotIn(b['id'],str(payload))
    def test_integrity_failure_not_counted_as_valid(self):
        a=self.workflow.acquire('transcription error',historical=True); self.workflow.audit(a['id'])
        (self.ledger.evidence/a['digest']).write_text('tampered')
        data=snapshot(self.ledger); self.assertEqual(data['jobs'][0]['audit']['integrity'],'failed')
        self.assertIn('1 excluded',report(data)); self.assertNotIn('2026-12-11',report(data))
    def test_bounded_samples_and_exact_counts(self):
        for _ in range(4): self.workflow.acquire('clean')
        data=snapshot(self.ledger,limit=2)
        self.assertEqual(data['queue_total'],4); self.assertEqual(len(data['jobs']),2)
        self.assertTrue(data['queue_sample_truncated'])
    def test_history_is_not_current_queue(self):
        a=self.workflow.acquire('transcription error',historical=True); j=self.workflow.audit(a['id'])
        self.workflow.correct(a['id'],j['revision'],'reviewer',{'collection_date':'2026-12-12'})
        data=snapshot(self.ledger); self.assertEqual(data['queue_total'],1); self.assertEqual(data['audit_history_total'],2)
        self.assertEqual(data['jobs'][0]['audit']['states'],{'match':2})
        self.assertEqual(data['other_history'][0]['states']['mismatch'],1)
    def test_overview_not_action(self):
        self.assertFalse(is_overview('Analyze records and commit corrections','general'))
        self.assertFalse(is_overview('Analyze records and run a new audit','general'))
        self.assertFalse(is_overview('Analyze records','audit 1: date'))

    def test_readable_summary_preserves_details(self):
        a=self.workflow.acquire('transcription error',historical=True); self.workflow.audit(a['id'])
        summary,details=report(snapshot(self.ledger)).split('\n\n--- Audit details ---\n\n',1)
        self.assertIn('Incorrect information: 1',summary)
        self.assertNotIn(a['order_id'],summary)
        self.assertIn(a['order_id'],details)
        self.assertIn('2026-12-11',details)

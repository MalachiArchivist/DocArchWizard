import json
import tempfile
import unittest
from unittest.mock import patch
from contextlib import closing
from docarchwizard.agent_core import Agent
from docarchwizard.agent_actions import ActionGateway, parse_reply
from docarchwizard.batch_tools import requested_tool, result_text
from docarchwizard.store import Ledger
from docarchwizard.workflows import Workflows

class NoModel:
    def respond(self, messages): raise AssertionError('Explicit workflow must not depend on model inference')

class BatchTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.ledger=Ledger(tmp.name); self.gateway=ActionGateway(self.ledger); self.workflow=Workflows(self.ledger)
    def request(self, text):
        reply,action=parse_reply(Agent(self.ledger,NoModel()).ask(text))
        self.assertIn('authorize',reply)
        return self.gateway.propose(action)
    def test_exact_user_request_and_actual_results(self):
        aid=self.request('I need you to run QA analysis for me, load some demos and run them through.')
        self.assertEqual(self.workflow.jobs(),[])
        with self.assertRaises(ValueError): self.gateway.execute(aid,'reviewer')
        result=self.gateway.execute(aid,'reviewer',confirmed=True)
        self.assertEqual(result['counts'],{'registered':1,'qa review':3})
        self.assertEqual(len(self.ledger.recent()),4)
        for job in result['jobs']:
            self.assertEqual(json.loads(self.ledger.get(job['audit_id'])['payload'])['provenance']['agent_request'],aid)
        self.assertIn('2026-12-11',result_text(result))
        self.assertEqual(json.loads(self.gateway.get(aid)['result']),result)
        with self.assertRaises(ValueError): self.gateway.execute(aid,'reviewer',confirmed=True)
    def test_load_then_audit_exact_scope(self):
        aid=self.request('Load demo documents')
        self.gateway.execute(aid,'r',confirmed=True)
        self.assertEqual(len(self.workflow.jobs('awaiting audit')),4)
        self.assertEqual(self.ledger.recent(),[])
        aid=self.request('Run QA/QC on the pending queue')
        new=self.workflow.acquire('clean',historical=True)
        result=self.gateway.execute(aid,'r',confirmed=True)
        self.assertEqual(len(result['jobs']),4)
        self.assertEqual(self.workflow.get(new['id'])['state'],'awaiting audit')
    def test_denial_and_stale_batch(self):
        aid=self.request('Load demos'); self.gateway.deny(aid,'r')
        self.assertEqual(self.workflow.jobs(),[])
        with self.assertRaises(ValueError): self.gateway.execute(aid,'r',confirmed=True)
        a=self.workflow.acquire('clean',historical=True); b=self.workflow.acquire('clean',historical=True)
        aid=self.request('Run audits on all pending records')
        self.workflow.audit(a['id'])
        with self.assertRaises(ValueError): self.gateway.execute(aid,'r',confirmed=True)
        self.assertEqual(self.workflow.get(b['id'])['state'],'awaiting audit')
        self.assertEqual(self.gateway.get(aid)['state'],'failed')
    def test_atomic_failure(self):
        aid=self.request('Load demos and run QA')
        original=Workflows.evaluate
        def fail_second(w,job,record):
            if record['collection_date']=='2026-12-11': raise ValueError('Injected failure')
            return original(w,job,record)
        with patch.object(Workflows,'evaluate',fail_second):
            with self.assertRaises(ValueError): self.gateway.execute(aid,'r',confirmed=True)
        self.assertEqual(self.workflow.jobs(),[])
        self.assertEqual(self.ledger.recent(),[])
        self.assertEqual(self.gateway.get(aid)['state'],'failed')
    def test_tampered_queue_rolls_back(self):
        a=self.workflow.acquire('clean',historical=True); b=self.workflow.acquire('clean',historical=True)
        aid=self.request('Run audits on the pending queue')
        (self.ledger.evidence/a['digest']).write_text('tampered')
        with self.assertRaises(ValueError): self.gateway.execute(aid,'r',confirmed=True)
        self.assertEqual(self.workflow.get(b['id'])['state'],'awaiting audit')
        self.assertEqual(self.ledger.recent(),[])
    def test_read_only_or_negated_not_batch(self):
        for text in ('Do not load demos','How do I load demos and run QA?', 'Explain how to run QA on the queue','Load demos and correct them','Analyze the demo COCs'):
            self.assertIsNone(requested_tool(text),text)
        self.assertIsNone(requested_tool('Load demos','audit 1: sample_id'))
        self.assertIn('no saved records',Agent(self.ledger,NoModel()).ask('Can you analize chain of custodies for me? There should be demos with errors already within this application.'))
    def test_queue_bound(self):
        for _ in range(21): self.workflow.acquire('clean',historical=True)
        with self.assertRaisesRegex(ValueError,'exceeds 20'): self.request('Run QA on all pending records')
        self.assertEqual(len(self.workflow.jobs('awaiting audit')),21)

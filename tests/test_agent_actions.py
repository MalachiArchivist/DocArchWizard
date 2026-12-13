import json
import tempfile
import unittest
from contextlib import closing
from docarchwizard.agent_actions import ActionGateway, parse_reply, job_context
from docarchwizard.store import Ledger
from docarchwizard.workflows import Workflows

class ActionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.ledger=Ledger(self.tmp.name); self.gateway=ActionGateway(self.ledger); self.workflow=Workflows(self.ledger)
    def proposal(self,tool='audit_job',scenario='clean'):
        job=self.workflow.acquire(scenario,historical=True)
        if tool=='correct_job': job=self.workflow.audit(job['id'])
        aid=self.gateway.propose({'tool':tool,'job_id':job['id']}); return job,aid
    def test_explicit_approval_and_provenance(self):
        job,aid=self.proposal()
        with self.assertRaises(ValueError): self.gateway.execute(aid,'reviewer')
        self.assertEqual(self.workflow.get(job['id'])['state'],'awaiting audit')
        result=self.gateway.execute(aid,'reviewer',confirmed=True)
        self.assertEqual(result['state'],'registered')
        self.assertEqual(self.gateway.get(aid)['state'],'completed')
        self.assertEqual(json.loads(self.ledger.get(result['audit_id'])['payload'])['provenance']['agent_request'],aid)
        with self.assertRaises(ValueError): self.gateway.execute(aid,'reviewer',confirmed=True)
    def test_correction_and_reverify(self):
        job,aid=self.proposal('correct_job','transcription error')
        self.assertEqual(self.gateway.get(aid)['snapshot']['changes'],{'collection_date':'2026-12-12'})
        result=self.gateway.execute(aid,'reviewer',confirmed=True)
        self.assertEqual(result['state'],'registered'); self.assertEqual(result['revision'],2)
        self.assertEqual(json.loads(self.workflow.get(job['id'])['record'])['collection_date'],'2026-12-12')
    def test_denied(self):
        job,aid=self.proposal(); self.gateway.deny(aid,'reviewer')
        with self.assertRaises(ValueError): self.gateway.execute(aid,'reviewer',confirmed=True)
        self.assertEqual(self.workflow.get(job['id'])['state'],'awaiting audit')
    def test_stale(self):
        job,aid=self.proposal(); self.workflow.audit(job['id'])
        with self.assertRaises(ValueError): self.gateway.execute(aid,'reviewer',confirmed=True)
        self.assertEqual(self.gateway.get(aid)['state'],'failed')
    def test_same_revision_value_change(self):
        job,aid=self.proposal()
        with closing(self.ledger.connect()) as c,c:
            c.execute('UPDATE demo_jobs SET record=? WHERE id=?',(json.dumps({'sample_id':'different','collection_date':'2026-12-12'}),job['id']))
        with self.assertRaises(ValueError): self.gateway.execute(aid,'reviewer',confirmed=True)
        self.assertEqual(self.workflow.get(job['id'])['state'],'awaiting audit')
    def test_unsupported_correction(self):
        job=self.workflow.acquire('uncertain sample',historical=True); self.workflow.audit(job['id'])
        with self.assertRaises(ValueError): self.gateway.propose({'tool':'correct_job','job_id':job['id']})
    def test_action_parser_and_queue(self):
        job,aid=self.proposal(); action={'tool':'audit_job','job_id':job['id']}
        self.assertEqual(parse_reply(json.dumps({'reply':'Request audit','action':action})),('Request audit',action))
        self.assertEqual(parse_reply('Audit it'),('Audit it',None))
        with self.assertRaises(ValueError): parse_reply(json.dumps({'reply':'Run','action':{'tool':'sql','job_id':job['id']}}))
        with self.assertRaises(ValueError): self.gateway.propose({**action,'changes':{'anything':'anything'}})
        self.assertEqual(job_context(self.ledger)['counts'],{'awaiting audit':1})
    def test_tampered_evidence(self):
        job,aid=self.proposal(); (self.ledger.evidence/job['digest']).write_text('tampered')
        with self.assertRaises(ValueError): self.gateway.execute(aid,'reviewer',confirmed=True)
        self.assertEqual(self.workflow.get(job['id'])['state'],'awaiting audit')

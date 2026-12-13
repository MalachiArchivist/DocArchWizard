import tempfile
import unittest
from contextlib import closing
from docarchwizard.store import Ledger
from docarchwizard.workflows import Workflows

class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.ledger=Ledger(self.tmp.name); self.w=Workflows(self.ledger)
    def test_intake_is_not_audit(self):
        j=self.w.acquire('clean'); self.assertEqual(j['state'],'awaiting audit'); self.assertEqual(self.ledger.recent(),[])
        self.assertEqual(self.w.audit(j['id'])['state'],'registered')
    def test_intake_holds_missing_or_uncertain(self):
        for s in ('missing date','uncertain sample'):
            j=self.w.acquire(s); self.assertEqual(j['state'],'intake review'); self.assertIsNone(j['record'])
            with self.assertRaises(ValueError): self.w.audit(j['id'])
    def test_independent_correction_and_verification(self):
        j=self.w.acquire('transcription error'); j=self.w.audit(j['id']); self.assertEqual(j['state'],'qa review')
        original_audit=j['audit_id']; j,props=self.w.proposals(j['id']); self.assertEqual(len(props),1)
        fixed=self.w.correct(j['id'],j['revision'],'Reviewer',{'collection_date':props[0].observed}); self.assertEqual(fixed['state'],'registered'); self.assertNotEqual(fixed['audit_id'],original_audit)
        self.assertEqual(len(self.ledger.recent()),2)
        with closing(self.ledger.connect()) as c:
            e=c.execute('SELECT * FROM demo_corrections').fetchone(); self.assertEqual(e['audit_id'],original_audit); self.assertEqual(e['verified_audit_id'],fixed['audit_id'])
    def test_historical_review_independent_of_intake(self):
        j=self.w.acquire('missing date',historical=True); j=self.w.audit(j['id']); self.assertEqual(j['origin'],'historical demo'); self.assertEqual(j['state'],'qa review'); self.assertEqual(self.w.proposals(j['id'])[1],[])
    def test_stale_and_unsupported_corrections_rejected(self):
        j=self.w.audit(self.w.acquire('transcription error')['id'])
        for rev,who,changes in [(0,'R',{'collection_date':'2026-12-12'}),(1,'R',{'sample_id':'X'}),(1,'R',{'collection_date':'2026-12-01'}),(1,'',{'collection_date':'2026-12-12'})]:
            with self.assertRaises(ValueError): self.w.correct(j['id'],rev,who,changes)
        self.assertEqual(self.w.get(j['id']),j); self.assertEqual(len(self.ledger.recent()),1)
    def test_evidence_tamper_blocks_audit(self):
        j=self.w.acquire('clean'); (self.ledger.evidence/j['digest']).write_text('tampered')
        with self.assertRaises(ValueError): self.w.audit(j['id'])
        self.assertEqual(self.w.get(j['id'])['state'],'awaiting audit')
    def test_correction_rollback_on_evidence_failure(self):
        j=self.w.audit(self.w.acquire('transcription error')['id']); (self.ledger.evidence/j['digest']).write_text('tampered')
        with self.assertRaises(ValueError): self.w.correct(j['id'],j['revision'],'R',{'collection_date':'2026-12-12'})
        self.assertEqual(self.w.get(j['id']),j)
    def test_persistent_job_and_duplicate_audit_rejection(self):
        j=self.w.acquire('clean'); other=Workflows(Ledger(self.tmp.name)); self.assertEqual(other.get(j['id']),j); other.audit(j['id'])
        with self.assertRaises(ValueError): self.w.audit(j['id'])

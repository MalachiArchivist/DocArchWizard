import tempfile
import unittest
from docarchwizard.store import Ledger
from docarchwizard.impact import ImpactLedger

class ImpactTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup); self.impact=ImpactLedger(Ledger(self.tmp.name))
    def record(self,key='a',synthetic=False,human=600):
        return self.impact.record(key,'2026-12-13','qa/qc',3600,human,30,'baseline-1',synthetic=synthetic)
    def report(self,synthetic=False):
        return self.impact.report('2026-12-01','2026-12-31',hourly_cents=3600,software_cents=500,synthetic=synthetic)
    def test_empty(self): self.assertIsNone(self.report()['estimated_labor_value_cents'])
    def test_dedup_and_conflict(self):
        self.assertTrue(self.record()); self.assertFalse(self.record())
        with self.assertRaises(ValueError): self.record(human=601)
        self.assertEqual(self.report()['operations'],1)
    def test_synthetic_separation(self):
        self.record('a',True); self.assertEqual(self.report()['operations'],0); self.assertEqual(self.report(True)['operations'],1)
    def test_time_and_value(self):
        self.record(); r=self.report(); self.assertEqual(r['recovered_seconds'],3000); self.assertEqual(r['estimated_labor_value_cents'],3000); self.assertEqual(r['estimated_net_value_cents'],2500); self.assertEqual(r['roi_percent'],500)
    def test_negative_value_and_oversight(self):
        self.record(human=4000); self.impact.record('b','2026-12-13','oversight',0,100,0,'baseline-1',synthetic=False)
        self.assertEqual(self.report()['recovered_seconds'],-500)
    def test_bad_inputs(self):
        with self.assertRaises(ValueError): self.record(human=-1)
        with self.assertRaises(ValueError): self.impact.report('2026-12-31','2026-12-01',hourly_cents=1,software_cents=0)

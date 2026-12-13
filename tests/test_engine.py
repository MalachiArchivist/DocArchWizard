import unittest
from docarchwizard.engine import *
from docarchwizard.fixtures import CASES, ORDERS, run_case

class EngineTests(unittest.TestCase):
    def test_cases(self):
        expected={'Clean comparison':State.MATCH,'Wrong order':State.BLOCKED,'Ambiguous label':State.BLOCKED,'Wrong sample':State.MISMATCH,'Illegible sample':State.UNCERTAIN,'Missing date':State.MISSING,'Unreadable label':State.BLOCKED}
        for name,state in expected.items():
            with self.subTest(name=name): self.assertIn(state,[f.state for f in run_case(name).findings]); self.assertEqual(run_case(name).clean,name=='Clean comparison')
    def test_identity(self):
        for labels in [[],['demo-1001'],[' DEMO-1001'],['DEMO-1001 '],['DEMO-1001','DEMO-1001'],['UNKNOWN'],['']]:
            with self.subTest(labels=labels): self.assertEqual(compare(labels,'',{},MockOrders(ORDERS)).findings[0].state,State.BLOCKED)
    def test_no_lookup_on_conflict(self):
        class Never:
            def lookup(self,order_id): raise AssertionError('Must not query')
        self.assertFalse(compare(['DEMO-1001'],'DEMO-1002',{},Never()).clean)
    def test_preserve_exact_sample(self):
        for v in ['syn-a001','SYN-A001 ','SYN-A01']:
            self.assertEqual(classify('sample_id',Evidence(v),'SYN-A001')[0],State.MISMATCH)
    def test_uncertain_even_if_equal(self):
        self.assertEqual(classify('sample_id',Evidence('A',True),'A')[0],State.UNCERTAIN)
    def test_missing_reference(self):
        self.assertEqual(classify('sample_id',Evidence('A'),'')[0],State.MISSING)
    def test_bad_dates(self):
        for value in ['2026-02-30','2026-2-01','12/11/2026','20261211','2026-12-11 ']:
            self.assertEqual(classify('collection_date',Evidence(value),value)[0],State.INVALID)
    def test_leap_date(self): self.assertTrue(valid_date('2024-02-29'))
    def test_mock_copy(self):
        p=MockOrders(ORDERS); p.lookup('DEMO-1001')['sample_id']='wrong'; self.assertEqual(p.lookup('DEMO-1001')['sample_id'],'SYN-A001')

import tempfile
import unittest
from docarchwizard.intake import DEMO_BATCH, process_demo
from docarchwizard.store import Ledger

class IntakeTests(unittest.TestCase):
    def test_demo_routes_and_persists(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger=Ledger(tmp)
            results=[process_demo(ledger,case,i+1) for i,case in enumerate(DEMO_BATCH)]
            self.assertEqual([r.registered for r in results],[True,False,True,False,True])
            self.assertEqual(len(ledger.recent()),5)
            for r in results: self.assertTrue(ledger.verify(ledger.get(r.audit_id)['digest']))
    def test_failed_save_does_not_return_registration(self):
        class BrokenLedger(Ledger):
            def save(self,*args,**kwargs): raise OSError('simulated disk error')
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(OSError): process_demo(BrokenLedger(tmp),'Clean comparison',1)

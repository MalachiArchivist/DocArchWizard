import tempfile
import unittest
from pathlib import Path
from docarchwizard.workspace import launch_workspace
from docarchwizard.store import Ledger
from docarchwizard.accounts import Accounts

class WorkspaceTests(unittest.TestCase):
    def test_disposable_and_legacy_untouched(self):
        with tempfile.TemporaryDirectory() as root:
            base=Path(root); legacy=base/'prototype'; legacy.mkdir(); old=legacy/'audits.sqlite3'; old.write_bytes(b'legacy')
            with launch_workspace(base,False) as w:
                self.assertTrue(w.development); self.assertEqual(w.runtime,legacy)
                first=w.data; Accounts(Ledger(first)).bootstrap('admin','Test User','test-password-long')
                w.preferences.write_text('theme=Dark')
            self.assertFalse(first.exists())
            with launch_workspace(base,False) as w:
                self.assertNotEqual(first,w.data); self.assertTrue(Accounts(Ledger(w.data)).empty()); self.assertFalse(w.preferences.exists())
            self.assertEqual(old.read_bytes(),b'legacy')
    def test_distribution_persists_and_isolated(self):
        with tempfile.TemporaryDirectory() as root:
            with launch_workspace(root,True) as w:
                self.assertFalse(w.development); data=w.data; w.preferences.write_text('theme=Dark'); Accounts(Ledger(data)).bootstrap('admin','Test User','test-password-long')
            with launch_workspace(root,False) as w:
                self.assertTrue(Accounts(Ledger(w.data)).empty()); self.assertNotEqual(w.runtime,data)
            with launch_workspace(root,True) as w:
                self.assertEqual(data,w.data); self.assertFalse(Accounts(Ledger(data)).empty()); self.assertEqual(w.preferences.read_text(),'theme=Dark')

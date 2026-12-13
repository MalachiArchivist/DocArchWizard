import tempfile
import unittest
from contextlib import closing
from docarchwizard.store import Ledger
from docarchwizard.accounts import Accounts, Identity

class AccountsTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.ledger=Ledger(t.name); self.accounts=Accounts(self.ledger); self.password='long-demo-password'; self.admin=self.accounts.bootstrap('admin','Administrator',self.password)
    def test_bootstrap_and_persistence(self):
        self.assertFalse(self.accounts.empty()); self.assertEqual(Accounts(self.ledger).authenticate('ADMIN',self.password),self.admin)
        with self.assertRaises(ValueError): self.accounts.bootstrap('another','Another',self.password)
        with closing(self.ledger.connect()) as c:
            r=c.execute('SELECT * FROM local_users').fetchone(); self.assertNotEqual(r['digest'],self.password.encode()); self.assertEqual(len(r['salt']),16)
    def test_user_creation_gate(self):
        with self.assertRaises(ValueError): self.accounts.create(self.admin,'wrong','employee','Employee',self.password)
        op=self.accounts.create(self.admin,self.password,'employee','Employee',self.password)
        self.assertEqual(self.accounts.authenticate('employee',self.password),op)
        with self.assertRaises(ValueError): self.accounts.create(op,self.password,'other','Other',self.password)
        with self.assertRaises(ValueError): self.accounts.users(Identity('employee','Employee','Administrator'),self.password)
    def test_disable_and_reset(self):
        self.accounts.create(self.admin,self.password,'employee','Employee',self.password)
        self.accounts.set_active(self.admin,self.password,'employee',False); self.assertIsNone(self.accounts.authenticate('employee',self.password))
        self.accounts.reset(self.admin,self.password,'employee','new-long-password'); self.accounts.set_active(self.admin,self.password,'employee',True)
        self.assertIsNone(self.accounts.authenticate('employee',self.password)); self.assertIsNotNone(self.accounts.authenticate('employee','new-long-password'))
        with self.assertRaises(ValueError): self.accounts.set_active(self.admin,self.password,'admin',False)
    def test_lockout(self):
        for _ in range(5): self.assertIsNone(self.accounts.authenticate('admin','wrong'))
        self.assertIsNone(self.accounts.authenticate('admin',self.password))
    def test_bad_inputs(self):
        for username,pw in [('x',self.password),('valid','short'),('admin',self.password)]:
            with self.assertRaises(ValueError): self.accounts.create(self.admin,self.password,username,'Name',pw)

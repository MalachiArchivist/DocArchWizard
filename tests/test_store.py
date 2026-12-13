import unittest
import tempfile
from pathlib import Path
import sqlite3
from unittest.mock import patch
from docarchwizard.store import Ledger
from docarchwizard.fixtures import run_case

class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.base=Path(self.tmp.name); self.source=self.base/'coc.txt'; self.source.write_bytes(b'synthetic evidence'); self.ledger=Ledger(self.base/'runtime')
    def test_preserve_and_dedupe(self):
        d=self.ledger.preserve(self.source); self.assertTrue(self.ledger.verify(d)); self.assertEqual(self.ledger.preserve(self.source),d); self.assertEqual(len(list(self.ledger.evidence.iterdir())),1); self.assertEqual(self.source.read_bytes(),b'synthetic evidence')
    def test_tampering(self):
        d=self.ledger.preserve(self.source); (self.ledger.evidence/d).write_bytes(b'tamper'); self.assertFalse(self.ledger.verify(d))
        with self.assertRaises(ValueError): self.ledger.save(d,'coc.txt',run_case('Clean comparison'))
        with self.assertRaises(ValueError): self.ledger.preserve(self.source)
    def test_history_reopen(self):
        d=self.ledger.preserve(self.source); aid=self.ledger.save(d,self.source.name,run_case('Wrong sample')); self.ledger.review(aid,'QA','Investigate')
        other=Ledger(self.base/'runtime'); self.assertEqual(other.recent()[0]['id'],aid); self.assertEqual(other.get(aid)['reviews'][0]['note'],'Investigate')
    def test_bad_review(self):
        with self.assertRaises(ValueError): self.ledger.review(1,'','note')
        with self.assertRaises(sqlite3.IntegrityError): self.ledger.review(999,'QA','note')
    def test_empty(self):
        self.source.write_bytes(b''); self.assertRaises(ValueError,self.ledger.preserve,self.source); self.assertEqual(list(self.ledger.evidence.iterdir()),[])
    def test_size_limit(self):
        with patch('docarchwizard.store.MAX_FILE',4): self.assertRaises(ValueError,self.ledger.preserve,self.source)
        self.assertEqual(list(self.ledger.evidence.iterdir()),[])
    def test_invalid_digest(self): self.assertFalse(self.ledger.verify('../coc.txt'))
    def test_unsupported(self):
        p=self.base/'test.exe'; p.write_bytes(b'data'); self.assertRaises(ValueError,self.ledger.preserve,p)

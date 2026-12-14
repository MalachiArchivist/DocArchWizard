import tempfile
import unittest
import shutil
from pathlib import Path
from docarchwizard.raster_review import reconcile,run_batch
from docarchwizard.store import Ledger
from docarchwizard.simulator import generate_batch

class RasterReviewTests(unittest.TestCase):
    def test_empty(self):
        with self.assertRaises(ValueError): reconcile([], {})
    def test_bad_identity(self):
        result=reconcile([{'pages':[{'words':[],'profile':None}]}],{})
        self.assertFalse(result.clean)
        self.assertEqual(result.findings[0].state.value,'blocked')
    @unittest.skipUnless(shutil.which('tesseract') and __import__('importlib').util.find_spec('cairosvg'),'optional OCR runtime')
    def test_real_batch(self):
        import cairosvg
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); ledger=Ledger(root/'ledger')
            folder=generate_batch(root/'batch',count=2,render=lambda svg,p:p.write_bytes(cairosvg.svg2png(bytestring=svg)))
            shutil.rmtree(folder/'evaluation_keys')
            results=run_batch(ledger,folder)
            self.assertEqual(len(results),2)
            self.assertTrue(all('audit_id' in r for r in results),results)
            self.assertTrue(all(r['state']=='review required' for r in results))
            self.assertEqual(len(ledger.recent()),2)

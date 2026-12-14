import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET
from docarchwizard.simulator import generate_batch, make_case, pages, PROFILES

class SimulatorTests(unittest.TestCase):
    def test_profiles_and_repeatability(self):
        for profile in PROFILES:
            a=make_case(42,0,profile,'clean'); self.assertEqual(a,make_case(42,0,profile,'clean')); self.assertEqual(a[0],a[1]); self.assertFalse(a[2]); self.assertTrue(a[0]['samples'])
    def test_every_discrepancy(self):
        for i in range(1,7):
            source,ref,issues=make_case(42,i,'drinking-water','mixed'); self.assertTrue(issues); self.assertNotEqual(source,ref)
    def test_visible_only_and_pagination(self):
        source,ref,issues=make_case(42,1,'private-client','stress'); source['samples']*=6
        docs=list(pages(source,'private-client','stress')); self.assertGreater(len(docs),1)
        for doc in docs:
            ET.fromstring(doc); self.assertIn(b'TRAINING ONLY',doc); self.assertNotIn(b'expected_issues',doc); self.assertNotIn(b'23:59',doc)
    def test_batch_integrity_and_isolation(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest=generate_batch(Path(tmp)/'batch',count=15,difficulty='stress')
            manifest=json.loads((dest/'manifest.json').read_text()); self.assertEqual(len(manifest['documents']),15)
            self.assertEqual(len(list((dest/'evaluation_keys').glob('*.json'))),15)
            self.assertEqual(len(list((dest/'mock_lims').glob('*.json'))),15)
            for item in manifest['documents']:
                for f in item['files']:
                    data=(dest/'documents'/f['name']).read_bytes(); self.assertEqual(hashlib.sha256(data).hexdigest(),f['sha256'])
            self.assertTrue(all(p.suffix=='.svg' for p in (dest/'documents').iterdir()))
            with self.assertRaises(FileExistsError): generate_batch(dest)
    def test_invalid_and_atomic_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp)/'batch'
            with self.assertRaises(ValueError): generate_batch(dest,count=501)
            def fail(svg,path): raise RuntimeError('render failed')
            with self.assertRaises(RuntimeError): generate_batch(dest,count=1,render=fail)
            self.assertFalse(dest.exists()); self.assertFalse(list(Path(tmp).iterdir()))

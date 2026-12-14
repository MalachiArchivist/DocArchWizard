import importlib.util
import io
import shutil
import tempfile
import unittest
from pathlib import Path
from docarchwizard.document_scan import Word, parse_tsv, region, synthetic_fields, scan
from docarchwizard.store import Ledger
from docarchwizard.simulator import make_case, pages

class ScannerTests(unittest.TestCase):
    def test_coordinates_and_confidence(self):
        raw='level\tleft\ttop\twidth\theight\tconf\ttext\n5\t10\t20\t30\t40\t88.5\tHello\n'
        words=parse_tsv(raw,100,100)
        self.assertEqual(words,[Word('Hello',88.5,(.1,.2,.4,.6))])
        self.assertEqual(region(words,(0,0,1,1))['value'],'Hello')
        self.assertIsNone(region(words,(.8,.8,1,1))['confidence'])
    def test_unknown_layout_never_guesses(self):
        self.assertEqual(synthetic_fields([Word('Drinking water',99,(.1,.06,.3,.08))]),(None,{}))
    def test_no_ocr_runtime(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp, patch('docarchwizard.document_scan.shutil.which',return_value=None):
            with self.assertRaisesRegex(RuntimeError,'Tesseract'): scan(Ledger(tmp),'file.png')
    @unittest.skipUnless(shutil.which('tesseract') and all(importlib.util.find_spec(x) for x in ('cairosvg','PIL','pypdfium2')), 'optional real OCR test dependencies')
    def test_real_png_and_pdf(self):
        import cairosvg
        source,_,_=make_case(42,0,'drinking-water','clean')
        svg=next(pages(source,'drinking-water','clean'))
        with tempfile.TemporaryDirectory() as tmp:
            ledger=Ledger(Path(tmp)/'ledger')
            for ext,render in [('png',cairosvg.svg2png),('pdf',cairosvg.svg2pdf)]:
                with self.subTest(ext=ext):
                    path=Path(tmp)/('source.'+ext); path.write_bytes(render(bytestring=svg))
                    result=scan(ledger,path); page=result['pages'][0]
                    self.assertTrue(ledger.verify(result['digest']))
                    self.assertFalse(result['verified_extraction'])
                    self.assertEqual(page['profile'],'drinking-water')
                    self.assertEqual(page['fields']['company']['value'],source['fields']['company'])
                    self.assertEqual(page['samples'][0]['sample_id']['value'],source['samples'][0]['sample_id'])

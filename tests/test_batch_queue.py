import tempfile, unittest
from pathlib import Path
from docarchwizard.store import Ledger
from docarchwizard.batch_queue import BatchQueue

class BatchQueueTests(unittest.TestCase):
    def test_claim_once_and_restart(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); folder=root/'synthetic-one'; folder.mkdir(); ledger=Ledger(root/'data'); queue=BatchQueue(ledger)
            self.assertIsNone(queue.next(root)); (folder/'manifest.json').write_text('{}')
            item=queue.next(root); self.assertEqual(item,str(folder)); self.assertIsNone(BatchQueue(ledger).next(root)); queue.finish(item,False); self.assertIsNone(queue.next(root))
    def test_success_and_invalid_finish(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); folder=root/'synthetic-two'; folder.mkdir(); (folder/'manifest.json').write_text('{}'); queue=BatchQueue(Ledger(root/'data'))
            item=queue.next(root); queue.finish(item,True)
            with self.assertRaises(ValueError): queue.finish(item,True)

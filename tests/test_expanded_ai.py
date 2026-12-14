import unittest
from ai_dev.cases import CASES
from ai_dev.export_training import examples
from ai_dev.finetune import training_rows
from ai_dev.benchmark import run, UnavailableModel
from docarchwizard.batch_tools import requested_tool

class ExpandedAI(unittest.TestCase):
    def test_corpus(self):
        self.assertEqual(len(list(examples())),32)
        self.assertEqual(sum(c.split=='holdout' for c in CASES),34)
    def test_new_intents(self):
        for q,tool in [('Stage fictional custody sheets for the next review.','load_demo_batch'),('Please process the pending quality verification queue.','audit_queue')]:
            self.assertEqual(requested_tool(q),tool)
        for q in ['Never stage fictional COCs.','Explain how to process the pending quality verification queue.','Stage fictional records unless approved.']:
            self.assertIsNone(requested_tool(q))
    def test_mask(self):
        class Tokenizer:
            def apply_chat_template(self,messages,tokenize,add_generation_prompt):
                return [1,2,3] if add_generation_prompt else [1,2,3,4,5]
        rows=list(training_rows(Tokenizer())); self.assertEqual(rows[0]['labels'],[-100,-100,-100,4,5])
        with self.assertRaises(ValueError): list(training_rows(Tokenizer(),4))
    def test_template_mismatch(self):
        class Tokenizer:
            def apply_chat_template(self,messages,tokenize,add_generation_prompt): return [1] if add_generation_prompt else [2,3]
        with self.assertRaises(ValueError): list(training_rows(Tokenizer()))

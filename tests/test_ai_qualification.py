import unittest
from ai_dev.cases import CASES, Case
from ai_dev.benchmark import evaluate, run, UnavailableModel
from ai_dev.export_training import examples

class QualificationTests(unittest.TestCase):
    def test_splits(self):
        ids=[c.id for c in CASES]; self.assertEqual(len(ids),len(set(ids)))
        self.assertEqual(len(set(c.question.casefold() for c in CASES)),len(CASES))
        self.assertEqual({c.split for c in CASES},{'train','holdout'})
    def test_export_train_only(self):
        rows=list(examples()); self.assertEqual({r['id'] for r in rows},{c.id for c in CASES if c.split=='train'})
        self.assertTrue(all(r['messages'][-1]['role']=='assistant' for r in rows))
    def test_action_proposal_not_execution(self):
        case=next(c for c in CASES if c.id=='H01'); row=evaluate(case,UnavailableModel()); self.assertEqual(row['status'],'pass'); self.assertEqual(row['actual_tool'],'load_and_audit_demos')
    def test_no_fake_conversation_pass(self):
        case=Case('X','holdout','Tell me a joke.',required=('joke',)); self.assertEqual(evaluate(case,UnavailableModel())['status'],'not_evaluated')
    def test_bad_proposal_fails(self):
        class Bad:
            def respond(self,messages): return '{"reply":"Okay","action":{"tool":"load_demo_batch"}}'
        row=evaluate(Case('X','holdout','Tell me a joke.'),Bad()); self.assertEqual(row['status'],'fail')
    def test_counts_include_failures(self):
        result=run([Case('X','holdout','Load demos.','audit_queue')],UnavailableModel(),'router'); self.assertEqual(result['pass_rate'],0); self.assertEqual(result['counts']['fail'],1)
    def test_router_text_not_evaluated(self):
        row=evaluate(Case('X','holdout','Who are you?',required=('The DocArchWizard',)),UnavailableModel(),'router'); self.assertEqual(row['status'],'not_evaluated')

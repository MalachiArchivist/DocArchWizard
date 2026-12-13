import tempfile
import unittest
from docarchwizard.store import Ledger
from docarchwizard.workflows import Workflows
from docarchwizard.agent_actions import ActionGateway, parse_reply
from docarchwizard.agent_core import Agent, context_for
from docarchwizard.batch_tools import requested_tool
from docarchwizard.pipeline_history import history

class NoModel:
    def respond(self, messages): raise AssertionError('Explicit proposal should not call inference')

class PipelineHistoryTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.ledger=Ledger(tmp.name); self.workflow=Workflows(self.ledger); self.gateway=ActionGateway(self.ledger)
    def execute(self, tool):
        return self.gateway.execute(self.gateway.propose({'tool':tool}), 'reviewer', confirmed=True)
    def test_two_batches_and_correction_unique_counts(self):
        self.execute('load_and_audit_demos'); self.execute('load_and_audit_demos')
        rows,counts,pending=history(self.ledger,'audit')
        self.assertEqual(len(rows),8); self.assertEqual(counts,{'registered':2,'qa review':6}); self.assertEqual(pending,0)
        for job in rows:
            job,proposals=self.workflow.proposals(job['id'])
            if proposals:
                self.workflow.correct(job['id'],job['revision'],'r',{f.field:f.observed for f in proposals}); break
        self.assertEqual(history(self.ledger,'audit')[1],{'registered':3,'qa review':5})
    def test_intake_independent_and_retained(self):
        self.execute('run_demo_intake'); self.execute('run_demo_intake')
        self.assertEqual(history(self.ledger,'intake')[1],{'awaiting audit':4,'intake review':4})
        self.assertEqual(history(self.ledger,'audit')[0],[])
        self.execute('audit_queue'); self.assertEqual(len(history(self.ledger,'intake')[0]),8)
        self.assertEqual(len(history(self.ledger,'audit')[0]),4)
    def test_bounded_rows_exact_counts(self):
        self.execute('load_and_audit_demos'); rows,counts,pending=history(self.ledger,'audit',limit=2)
        self.assertEqual(len(rows),2); self.assertEqual(sum(counts.values()),4)
        exact=rows[0]['order_id']; selected,counts,_=history(self.ledger,'audit',search=exact.lower())
        self.assertEqual([r['order_id'] for r in selected],[exact]); self.assertEqual(sum(counts.values()),4)
        selected,_,_=history(self.ledger,'audit',state='registered'); self.assertEqual(len(selected),1)
    def test_exact_chat_requests(self):
        question='Hello, can you make some synthetic QA/QC chains of custody for me to analyze'
        agent=Agent(self.ledger,NoModel())
        for text,prior,expected in [(question,[],'load_demo_batch'),('Make synthetic ones',[{'role':'user','context':'general','message':question}],'load_demo_batch'),('do the synthetic intake workflow',[],'run_demo_intake')]:
            _,action=parse_reply(agent.ask(text,history=prior)); self.assertEqual(action,{'tool':expected})
        self.assertEqual(self.workflow.jobs(),[])
        self.assertIsNone(requested_tool('Make synthetic ones'))
        self.assertIsNone(requested_tool('Do not make synthetic COCs'))
        self.assertIsNone(requested_tool('Make synthetic COCs if approved by the client'))
        self.assertIsNone(requested_tool('Run QA and create demos unless empty',ledger=self.ledger))
    def test_conditional_queue_and_stale_approval(self):
        q='Run a qa/qc analysis for me. if there isnt one to analyze, create demo files to analyze'
        self.assertEqual(requested_tool(q,ledger=self.ledger),'load_if_empty_and_audit')
        aid=self.gateway.propose({'tool':'load_if_empty_and_audit'}); self.workflow.acquire('clean',historical=True)
        with self.assertRaisesRegex(ValueError,'no longer empty'): self.gateway.execute(aid,'r',confirmed=True)
        self.assertEqual(len(self.workflow.jobs()),1)
        self.assertEqual(requested_tool(q,ledger=self.ledger),'audit_queue')
        self.execute('audit_queue'); self.assertEqual(len(self.workflow.jobs()),1)
        self.execute('load_if_empty_and_audit'); self.assertEqual(len(self.workflow.jobs()),5)
    def test_selected_audit_context(self):
        result=self.execute('load_and_audit_demos'); aid=result['jobs'][1]['audit_id']
        blocks=context_for(self.ledger,'Explain the findings',f'audit {aid}: *')
        self.assertIn('collection_date',blocks[0]); self.assertIn('sample_id',blocks[0])

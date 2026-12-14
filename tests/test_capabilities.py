import tempfile
import unittest
from docarchwizard.store import Ledger
from docarchwizard.workflows import Workflows
from docarchwizard.agent_actions import ActionGateway
from docarchwizard.agent_history import AgentHistory
from docarchwizard.application_intelligence import snapshot
from docarchwizard.capabilities import registry, navigation_request, resolve_link, result_links, operation_request, link

class CapabilityTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.ledger=Ledger(tmp.name); self.workflow=Workflows(self.ledger)
        self.reg=registry(True,True)

    def test_role_and_environment(self):
        prod=registry(False,False)
        self.assertNotIn('simulator',{c.key for c in prod.available()})
        for text in ('Open Synthetic Laboratory','Open Agent Studio'):
            with self.assertRaises(ValueError): navigation_request(text,self.ledger,prod)
        with self.assertRaises(ValueError): operation_request('Load demos','general',[],self.ledger,prod)
        self.assertEqual(navigation_request('Take me to the QA/QC pipeline',self.ledger,prod)['key'],'qa')

    def test_exact_identity_and_no_mutation(self):
        job=self.workflow.acquire('transcription error',historical=True)
        before=self.workflow.jobs()
        target=navigation_request('Inspect original COC for '+job['order_id'],self.ledger,self.reg)
        cap,row=resolve_link(self.ledger,self.reg,target)
        self.assertEqual((cap.key,row['id']),('evidence',job['id']))
        self.assertEqual(before,self.workflow.jobs())
        self.assertIsNone(navigation_request('Do not open corrections',self.ledger,self.reg))
        with self.assertRaises(ValueError): navigation_request('Open work order DEMO-UNKNOWN',self.ledger,self.reg)

    def test_verified_result_buttons(self):
        job=self.workflow.audit(self.workflow.acquire('transcription error',historical=True)['id'])
        items=result_links(self.ledger,snapshot(self.ledger))
        self.assertEqual([i['key'] for i in items],['record','evidence','saved_audit'])
        for i in items: resolve_link(self.ledger,self.reg,i)
        (self.ledger.evidence/job['digest']).write_text('tampered')
        self.assertEqual(result_links(self.ledger,snapshot(self.ledger)),[])
        for i in items:
            with self.assertRaises(ValueError): resolve_link(self.ledger,self.reg,i)

    def test_untrusted_targets_rejected(self):
        for item in (link('missing','bad'),link('record','bad','../../file'),link('settings','bad','unexpected'),link('saved_audit','bad',True),link('audit_queue','bad')):
            with self.assertRaises(ValueError): resolve_link(self.ledger,self.reg,item)

    def test_persist_links(self):
        import json
        h=AgentHistory(self.ledger); session=h.new_session(); items=[link('qa','Open QA/QC')]
        h.message('Open QA/QC',role='assistant',model='DocArchWizard runtime',session=session,links=items)
        self.assertEqual(json.loads(AgentHistory(self.ledger).messages(session)[0]['links']),items)

    def test_explicit_operation_still_requires_approval(self):
        job=self.workflow.acquire('clean',historical=True)
        action=operation_request('Audit '+job['order_id'],'general',[],self.ledger,self.reg)
        self.assertEqual(action,{'tool':'audit_job','job_id':job['id']})
        gate=ActionGateway(self.ledger); aid=gate.propose(action,session='test')
        self.assertEqual(gate.get(aid)['state'],'pending')
        self.assertEqual(self.workflow.get(job['id'])['state'],'awaiting audit')
        self.assertIsNone(operation_request('Explain how to audit '+job['order_id'],'general',[],self.ledger,self.reg))
        gate.execute(aid,'test',confirmed=True)
        self.assertEqual(self.workflow.get(job['id'])['state'],'registered')

    def test_contextual_batch_proposal(self):
        prior=[{'role':'user','context':'general','message':'I need chains of custody'}]
        action=operation_request('Make synthetic ones','general',prior,self.ledger,self.reg)
        self.assertEqual(action,{'tool':'load_demo_batch'})
        self.assertEqual(self.workflow.jobs(),[])

import unittest,tempfile
from docarchwizard.order_audit import audit_order,demo_order
from docarchwizard.store import Ledger
from docarchwizard.agent_history import AgentHistory

class OrderTests(unittest.TestCase):
    def test_multiple_samples_and_analyses(self):
        a,b=demo_order(); result=audit_order(a,lambda _:b); rows={f.field:f.state.value for f in result.findings}
        self.assertEqual(rows['SYN-01.analysis.E. coli'],'mismatch'); self.assertEqual(rows['SYN-01.analysis.Turbidity'],'mismatch'); self.assertEqual(rows['SYN-02.collection_date'],'match'); self.assertFalse(result.clean)
    def test_exact_identity(self):
        a,b=demo_order(); b['order_id']='wrong'; self.assertEqual(audit_order(a,lambda _:b).findings[0].state.value,'blocked')
    def test_duplicate_samples(self):
        a,b=demo_order(); a['samples'].append(a['samples'][0]); self.assertEqual(audit_order(a,lambda _:b).findings[-1].state.value,'blocked')
    def test_examples_advisory(self):
        a,b=demo_order(); result=audit_order(a,lambda _:b,examples=[{'fields':{'matrix':'Wastewater'}}]); self.assertEqual(result.findings[-1].field,'pattern.matrix'); self.assertEqual(result.findings[-1].state.value,'uncertain')
    def test_profile_exception(self):
        a,b=demo_order(); a['fields']['client']='private'; b['fields']['client']='private'; p={'profile':'p','version':1,'data':{'fields':[dict(key=k,label=k,page=1,rect=[0,0,.1,.1]) for k in ('phone','client')],'rules':[dict(field='phone',mode='optional',source='demo'),dict(field='client',mode='required',source='demo'),dict(field='phone',mode='required',source='demo exception',when={'field':'client','equals':'private'})]}}; r=audit_order(a,lambda _:b,p); self.assertEqual(r.rule_version,'p:1'); self.assertTrue(any(f.field=='document.phone' and f.state.value=='missing' for f in r.findings))
    def test_feedback_persistence(self):
        with tempfile.TemporaryDirectory() as tmp:
            from pathlib import Path
            l=Ledger(tmp); a,b=demo_order(); p=Path(tmp)/'source.txt'; p.write_text('synthetic'); aid=l.save(l.preserve(p),p.name,audit_order(a,lambda _:b)); h=AgentHistory(l); h.message('Remember an exception'); h.feedback(aid,'matrix','false positive','profile','example only','reviewer'); h=AgentHistory(l); self.assertEqual(len(h.messages()),1); self.assertEqual(h.proposals()[0]['scope'],'profile')

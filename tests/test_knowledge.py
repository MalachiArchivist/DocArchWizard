import tempfile
import unittest
from pathlib import Path
from copy import deepcopy
from docarchwizard.store import Ledger
from docarchwizard.knowledge import Knowledge,evaluate,validate

def data():
    return dict(fields=[dict(key=k,label=k,page=1,rect=[0,0,.2,.2]) for k in ('email','client_type','matrix')],rules=[dict(field=k,mode=m,when=None,source='synthetic SOP') for k,m in [('email','optional'),('client_type','required'),('matrix','required')]]+[dict(field='email',mode='required',when=dict(field='client_type',equals='private'),source='synthetic exception')],instructions='example only')

class KnowledgeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup); self.ledger=Ledger(self.tmp.name); self.store=Knowledge(self.ledger); self.file=Path(self.tmp.name)/'blank.pdf'; self.file.write_bytes(b'%PDF synthetic test bytes')
    def test_condition(self):
        self.assertEqual(evaluate(data(),{'client_type':'private'})[0]['state'],'missing'); self.assertEqual(evaluate(data(),{'client_type':'company'})[0]['state'],'pass')
    def test_unknown_context(self):
        self.assertEqual(evaluate(data(),{})[0]['state'],'review'); self.assertEqual(evaluate(data(),{'client_type':'company'},['client_type'])[0]['state'],'review')
    def test_conflict(self):
        d=data(); d['rules'].append(dict(field='email',mode='prohibited',when=dict(field='matrix',equals='water'),source='other')); self.assertEqual(evaluate(d,{'client_type':'private','matrix':'water'})[0]['state'],'review')
    def test_duplicate_and_bad_region(self):
        d=data(); d['rules'].append(deepcopy(d['rules'][0])); self.assertRaises(ValueError,validate,d); d=data(); d['fields'][0]['rect']=[.9,0,.2,.2]; self.assertRaises(ValueError,validate,d)
    def test_versions_and_restore(self):
        p,v=self.store.save('Example',data(),template=self.file); self.store.activate(p,v,'reviewer','manual test'); d=data(); d['instructions']='new'; _,v2=self.store.save('Example',d,profile=p); self.assertEqual(v2,2); self.assertEqual(self.store.profiles()[0]['active'],1); self.store.activate(p,2,'reviewer','tested'); self.store.activate(p,1,'reviewer','restore'); self.assertEqual(Knowledge(self.ledger).profiles()[0]['active'],1); self.assertEqual(self.store.get(p,1)['data']['instructions'],'example only')
    def test_approval_gate(self):
        d=data(); d['rules']=[]; p,v=self.store.save('Draft',d,template=self.file); self.assertRaises(ValueError,self.store.activate,p,v,'reviewer','test'); self.assertRaises(ValueError,self.store.activate,p,v,'','')
    def test_tampering(self):
        p,v=self.store.save('Draft',data(),template=self.file); (self.ledger.evidence/self.store.get(p,v)['digest']).write_bytes(b'tampered'); self.assertRaises(ValueError,self.store.test,p,v,{}); self.assertRaises(ValueError,self.store.activate,p,v,'reviewer','test')
    def test_draft_from_old_version_keeps_template(self):
        p,v=self.store.save('Example',data(),template=self.file); first=self.store.get(p,v)['digest']; other=Path(self.tmp.name)/'other.pdf'; other.write_bytes(b'%PDF other'); self.store.save('Example',data(),template=other,profile=p); _,v3=self.store.save('Example',data(),profile=p,base_version=v); self.assertEqual(self.store.get(p,v3)['digest'],first)

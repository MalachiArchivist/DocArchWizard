"""Independent structured work-order reconciliation. No OCR or live LIMS access."""
from collections import Counter
from .engine import Audit, Finding, State, valid_date
from .knowledge import evaluate


def audit_order(source, lookup, profile=None, examples=()):
    """Source is independent structured extraction, not an intake database copy.

    Profile is an explicitly selected, approved version. Examples are advisory only.
    """
    order=source.get('order_id',''); findings=[]
    def add(field,a,b,state,reason):
        findings.append(Finding(field,str(a),str(b),state,reason,'structured synthetic COC'))
    if not isinstance(order,str) or not order.strip() or source.get('label_uncertain'):
        add('work_order',order,'',State.BLOCKED,'Exact readable work order required'); return Audit('',tuple(findings))
    ref=lookup(order)
    if ref is None or ref.get('order_id')!=order:
        add('work_order',order,'',State.BLOCKED,'No exact corresponding reference order'); return Audit(order,tuple(findings))
    version='structured-demo-1'
    values=source.get('fields',{}); remote=ref.get('fields',{}); uncertain=set(source.get('uncertain',[]))
    rules={}; targets={}
    if profile:
        version=f"{profile['profile']}:{profile['version']}"
        rules={r['field']:r for r in evaluate(profile['data'],values,uncertain)}
        targets={f['key']:f.get('target') or f['key'] for f in profile['data']['fields']}
    else:
        add('profile','Unconfigured','',State.BLOCKED,'No approved profile; comparison is demonstration only')
    for key in sorted(set(values)|set(rules)):
        a=values.get(key,''); target=targets.get(key,key); b=remote.get(target,''); rule=rules.get(key)
        if rule and rule['state']!='pass':
            state={'missing':State.MISSING,'invalid':State.INVALID}.get(rule['state'],State.UNCERTAIN)
            add('document.'+key,a,'',state,rule['reason']+' • '+', '.join(rule['sources']))
        if key in uncertain: add(key,a,b,State.UNCERTAIN,'Inspect source transcription')
        elif a!=b: add(key,a,b,State.MISSING if not a or not b else State.MISMATCH,'Source and reference differ')
        else: add(key,a,b,State.MATCH,'Exact comparison; document rules evaluated separately')
    for key in sorted(set(remote)-{targets.get(k,k) for k in set(values)|set(rules)}):
        add(key,'',remote[key],State.MISMATCH,'Unexpected reference field; inspect mapping')
    for side in (source,ref):
        rows=side.get('samples',[]); ids=[r.get('sample_id','') for r in rows]
        if not ids or any(not i for i in ids) or any(n>1 for n in Counter(ids).values()):
            add('samples',ids,'',State.BLOCKED,'Missing or duplicate sample identities; no row matching'); return Audit(order,tuple(findings),version)
    src={r['sample_id']:r for r in source['samples']}; dst={r['sample_id']:r for r in ref['samples']}
    for sid in sorted(set(src)|set(dst)):
        if sid not in src or sid not in dst:
            add('sample.'+sid,sid if sid in src else '',sid if sid in dst else '',State.MISSING,'Sample exists on only one side'); continue
        a,b=src[sid],dst[sid]
        for key in sorted((set(a)|set(b))-{'sample_id','analyses','uncertain'}):
            x,y=a.get(key,''),b.get(key,'')
            state=State.UNCERTAIN if key in a.get('uncertain',[]) else State.INVALID if key=='collection_date' and not valid_date(x) else State.MATCH if x==y and x else State.MISSING if not x or not y else State.MISMATCH
            add(f'{sid}.{key}',x,y,state,'Independent sample field comparison')
        for analysis in sorted(set(a.get('analyses',[]))|set(b.get('analyses',[]))):
            x=a.get('analyses',[]).count(analysis); y=b.get('analyses',[]).count(analysis)
            add(f'{sid}.analysis.{analysis}',x,y,State.MATCH if x==y else State.MISMATCH,'Requested analysis count comparison')
    # Exact categorical examples only; never infer mandatory rules from frequency.
    for key in ('matrix','sample_type'):
        expected={e.get('fields',{}).get(key) for e in examples if e.get('fields',{}).get(key)}
        if expected and values.get(key) and values[key] not in expected:
            add('pattern.'+key,values[key],', '.join(sorted(expected)),State.UNCERTAIN,'Unusual relative to selected verified examples; not proof of error')
    return Audit(order,tuple(findings),version)


def demo_order():
    source={'order_id':'DEMO-WO-005','fields':{'project':'Well 04','matrix':'Drinking Water','phone':''},'samples':[{'sample_id':'SYN-01','collection_date':'2026-12-12','collection_time':'09:35','analyses':['Total Coliform','E. coli']},{'sample_id':'SYN-02','collection_date':'2026-12-12','collection_time':'10:00','analyses':['Nitrate']}]}
    from copy import deepcopy
    ref=deepcopy(source); ref['fields']['matrix']='Wastewater'; ref['samples'][0]['collection_time']='09:53'; ref['samples'][0]['analyses']=['Total Coliform','Turbidity']
    return source,ref

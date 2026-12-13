"""Read-only application intelligence for the synthetic qualification environment.

No arbitrary SQL, no audit execution, no policy changes. Counts describe recorded
state, not a fresh audit. Historical findings are not current compliance claims.
"""
import json
import re
from collections import Counter
from contextlib import closing

LIMIT = 20
KNOWN_STATES = {'match', 'mismatch', 'missing', 'uncertain', 'invalid', 'blocked'}
APP = ('DocArchWizard is the local QA/QC and intake application. Its database contains '
       'synthetic work orders, preserved COC evidence, mock LIMS records, audit history, '
       'and approved company profiles. Element is not connected. Read-only analysis '
       'of saved results needs no operation approval; new audits and corrections do.')


def is_record_question(question):
    return bool(re.search(r'\b(?:cocs?|chains?\s+of\s+custod(?:y|ies)|work[ -]orders?|database|audit(?:s|ing)?|discrepanc(?:y|ies)|findings?|queue|records?|corrections?|samples?)\b', question, re.I))


def is_overview(question, context):
    # Only the narrow report intent bypasses the model. Requests to run/modify
    # or discuss individual findings use the existing proposal/model path.
    return (context == 'general' and is_record_question(question)
            and bool(re.search(r'\b(?:analy[sz]e|anali[sz]e|summari[sz]e|overview|statistics|how many|status|report)\b', question, re.I))
            and not re.search(r'\b(?:run|perform|start|fresh|new audit|re-?audit|commit|modify|change|fix|correct|delete|approve|update|execute)\b', question, re.I)
            and not re.search(r'\b(?:DEMO-[A-Z0-9-]+|audit\s+#?\d+)\b',question,re.I))


def snapshot(ledger, question='', limit=LIMIT):
    limit = max(1, min(int(limit), LIMIT))
    exact = re.search(r'\bDEMO-[A-Z0-9-]+\b', question, re.I)
    order = exact.group(0).upper() if exact else None
    with closing(ledger.connect()) as c:
        c.execute('PRAGMA query_only=ON')
        c.execute('BEGIN')
        has_jobs = c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='demo_jobs'").fetchone()
        counts = {}; jobs = []
        if has_jobs:
            counts = dict(c.execute('SELECT state,COUNT(*) FROM demo_jobs GROUP BY state'))
            if order:
                jobs = [dict(r) for r in c.execute('SELECT * FROM demo_jobs WHERE order_id=? LIMIT ?', (order,limit))]
            else:
                jobs = [dict(r) for r in c.execute('SELECT * FROM demo_jobs ORDER BY rowid DESC LIMIT ?', (limit,))]
        total = c.execute('SELECT COUNT(*) FROM audits').fetchone()[0]
        # Include qualification/manual history separately, not as current jobs.
        query = 'SELECT a.* FROM audits a'
        if has_jobs: query += ' WHERE NOT EXISTS (SELECT 1 FROM demo_jobs j WHERE j.audit_id=a.id)'
        historical = [dict(r) for r in c.execute(query+' ORDER BY a.id DESC LIMIT ?', (limit,))]
        current = {r['id']:dict(r) for r in c.execute('SELECT * FROM audits WHERE id IN ('+','.join('?' for _ in jobs)+')',tuple(j['audit_id'] for j in jobs))} if jobs else {}
    def detail(row):
        result = {'source':f"audit:{row['id']}", 'created':row['created']}
        if not ledger.verify(row['digest']):
            return {**result,'integrity':'failed','findings':[]}
        try:
            p = json.loads(row['payload']); findings=p['findings']
            if not isinstance(findings,list): raise ValueError('Invalid findings')
            result.update(order_id=p.get('order_id',''),rule_version=p.get('rule_version',''),integrity='verified',
                          checks=len(findings),states=dict(Counter(f['state'] for f in findings if f['state'] in KNOWN_STATES)),
                          findings=[{k:str(f.get(k,''))[:300] for k in ('field','observed','reference','state','explanation')} for f in findings if f.get('state')!='match'][:8])
        except (ValueError,TypeError,KeyError):
            result.update(integrity='invalid audit payload',findings=[])
        return result
    items=[]
    for j in jobs:
        item={k:j[k] for k in ('id','order_id','state','revision','audit_id','origin')}
        row=current.get(j['audit_id'])
        if row:
            if row['digest']!=j['digest']:
                item['audit']={'source':f"audit:{row['id']}",'integrity':'identity mismatch','findings':[]}
            else: item['audit']=detail(row)
        items.append(item)
    older=[detail(r) for r in historical] if not order else []
    return {'scope':'local synthetic records only; saved results, not a new audit',
            'queue_counts':counts,'queue_total':sum(counts.values()),'audit_history_total':total,
            'requested_order':order,'jobs':items,'other_history':older,'limit_per_group':limit,
            'queue_sample_truncated':not order and sum(counts.values())>len(items),
            'history_sample_truncated':total>len(older)+len(current)}


def report(data):
    counts=data['queue_counts']; jobs=data['jobs']; history=data['other_history']
    lines=['I checked the saved synthetic COC/work-order records in DocArchWizard’s local database. Element is not connected, and I did not run a new audit.',
           f"Work orders: {data['queue_total']}. Saved audit events (including repeat audits and qualification): {data['audit_history_total']}."]
    if counts: lines.append('Queue status: '+', '.join(f'{n} {state}' for state,n in sorted(counts.items()))+'.')
    if not data['queue_total'] and not data['audit_history_total']:
        return '\n\n'.join(lines+['There are no saved records to analyze yet. Load historical demo records or run the synthetic intake workflow first.'])
    lines.append(f"Reviewed saved findings for up to {data['limit_per_group']} recent queue records and {data['limit_per_group']} other audit events. Older records may be omitted; repeated historical audits are not distinct work orders.")
    issues=Counter(); verified=0; unavailable=0; examples=[]
    for j in jobs:
        a=j.get('audit')
        if not a: continue
        if a['integrity']!='verified': unavailable+=1; continue
        verified+=1
        for state,n in a['states'].items():
            if state!='match': issues[state]+=n
        for f in a['findings']:
            if len(examples)<6: examples.append(f"• {j['order_id']} [{a['source']}]: {f['field']} — {f['state']}; COC {f['observed']!r}, mock LIMS {f['reference']!r}. {f['explanation']}")
    lines.append(f'Current queue sample: {verified} saved audits with verified original evidence; {unavailable} excluded for integrity problems; {sum(issues.values())} non-matching findings in verified saved audits.')
    if issues: lines.append('Finding breakdown: '+', '.join(f'{n} {s}' for s,n in sorted(issues.items()))+'.')
    if examples: lines.extend(examples)
    if history:
        lines.append('Other saved history (not current queue status):')
        for a in history[:5]:
            if a['integrity']!='verified': lines.append(f"• [{a['source']}] excluded: {a['integrity']}.")
            else: lines.append(f"• [{a['source']}] {a.get('order_id') or 'unresolved identity'}: {a['checks']} checks; {sum(n for s,n in a['states'].items() if s!='match')} non-matching.")
    if counts.get('awaiting audit',0): lines.append('Some work orders still await QA/QC. A fresh audit requires your explicit authorization; this report did not change anything.')
    if counts.get('qa review',0): lines.append('Open Corrections to inspect flagged records and approve evidence-supported changes.')
    summary=[f"Work orders: {data['queue_total']} • {counts.get('registered',0)} registered • {counts.get('qa review',0)+counts.get('intake review',0)} need review • {counts.get('awaiting audit',0)} awaiting audit.", f"Recent sample: {verified} saved audits with verified evidence; {sum(issues.values())} non-matching findings."]
    friendly={'mismatch':'Incorrect information','missing':'Missing information','uncertain':'Uncertain information','invalid':'Invalid information','blocked':'Blocked checks'}
    summary.extend(f'{friendly.get(state,state)}: {n}' for state,n in sorted(issues.items()))
    if data['queue_sample_truncated']: summary.append(f"Detailed findings cover up to {data['limit_per_group']} recent work orders, not the entire queue.")
    if unavailable: summary.append(f'{unavailable} saved results could not be verified.')
    if issues: summary.append('Review flagged records and correct only evidence-supported differences; investigate missing or uncertain evidence.')
    summary.append('Saved synthetic results only; I did not run a new audit.')
    return '\n\n'.join(summary)+'\n\n--- Audit details ---\n\n'+'\n\n'.join(lines)

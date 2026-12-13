"""Conversation-linked execution receipts, grounded in the durable audit ledger."""
import json
import re
from contextlib import closing


def latest_receipt(ledger, session, request_id=None):
    if not session and request_id is None:
        return None
    with closing(ledger.connect()) as c:
        columns={r['name'] for r in c.execute('PRAGMA table_info(agent_actions)')}
        if 'session' not in columns:
            return None
        if request_id is not None:
            row=c.execute("SELECT * FROM agent_actions WHERE id=? AND state='completed'",(request_id,)).fetchone()
        else:
            row=c.execute("SELECT * FROM agent_actions WHERE session=? AND state='completed' ORDER BY id DESC LIMIT 1",(session,)).fetchone()
        if row is None:
            return None
        result=json.loads(row['result']); items=result.get('jobs') or ([result] if result.get('job_id') else [])
        receipt={'request_id':row['id'],'tool':row['tool'],'completed':row['decided'],'records':[]}
        for item in items[:20]:
            job=c.execute('SELECT * FROM demo_jobs WHERE id=?',(item['job_id'],)).fetchone()
            record={'job_id':item['job_id'],'order_id':job['order_id'] if job else item.get('order_id','unknown'), 'state_at_execution':item['state'],'audit_id':item.get('audit_id')}
            aid=item.get('audit_id')
            if aid:
                a=c.execute('SELECT * FROM audits WHERE id=?',(aid,)).fetchone()
                if a is None or not ledger.verify(a['digest']):
                    record['integrity']='unavailable'; receipt['records'].append(record); continue
                p=json.loads(a['payload'])
                if p.get('provenance',{}).get('agent_request')!=row['id'] or p.get('provenance',{}).get('job_id')!=item['job_id'] or p.get('order_id')!=record['order_id']:
                    record['integrity']='unavailable'; receipt['records'].append(record); continue
                record['integrity']='verified'; record['findings']=[{k:f.get(k,'') for k in ('field','state','observed','reference','explanation')} for f in p['findings'] if f['state']!='match']
            else:
                record['integrity']='not audited'
            receipt['records'].append(record)
        return receipt


def explicit_operation(question):
    if not is_result_followup(question): return None
    match=re.search(r'\boperation\s*#?([0-9]{1,12})\b',question,re.I)
    return int(match.group(1)) if match else None


def is_result_followup(question):
    q=question.lower()
    if re.search(r'\b(?:run|load|execute|correct|fix|commit|modify|delete|change|update|new audit|re-?audit)\b',q): return False
    if re.search(r'\b(?:all|entire|whole|every|historical|database|company-wide)\b|\bDEMO-[a-z0-9-]+\b',question,re.I): return False
    return bool(re.search(r'\b(?:errors?|issues?|results?|discrepanc(?:y|ies)|findings?|wrong|passed|failed|happen(?:ed)?|how many|those demos|last operation|operation\s*#?[0-9]+)\b',q))


def receipt_report(receipt):
    rows=receipt['records']; verified=[r for r in rows if r['integrity']=='verified']; issues=[(r,f) for r in verified for f in r['findings']]
    lines=[f"In the last completed operation (#{receipt['request_id']}), {len(rows)} synthetic work orders were processed. {len(verified)} have verified saved audit results."]
    if verified:
        lines.append(f"{len(issues)} non-matching findings across {sum(bool(r['findings']) for r in verified)} audited work orders; {sum(not r['findings'] for r in verified)} had no non-matching findings.")
    for r,f in issues:
        lines.append(f"• {r['order_id']} [audit:{r['audit_id']}]: {f['field']} — {f['state']}. COC {f['observed']!r}; mock LIMS {f['reference']!r}.")
    if len(rows)!=len(verified): lines.append(f"{len(rows)-len(verified)} records have no verified audit result available; no pass/fail claim is made for them.")
    lines.append('These are saved results from that operation, not a new audit or a claim about current record state. No live Element records were accessed.')
    summary=[f'Operation #{receipt["request_id"]}: {len(rows)} work orders processed.',f'{len(verified)} verified audits • {len(issues)} findings • {sum(not r["findings"] for r in verified)} with no findings.']
    for state in sorted({f['state'] for _,f in issues}):
        summary.append(f'{state.capitalize()}: {sum(f["state"]==state for _,f in issues)}')
    if len(rows)!=len(verified): summary.append(f'{len(rows)-len(verified)} records lack verified audit results.')
    summary.append('Saved synthetic results only; no new audit was performed.')
    return '\n\n'.join(summary)+'\n\n--- Audit details ---\n\n'+'\n\n'.join(lines)

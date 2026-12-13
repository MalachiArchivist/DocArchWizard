"""Bounded current-record history; unique work orders, not audit event counts."""
from contextlib import closing


def history(ledger, mode, limit=500, search="", state=""):
    if mode not in ('audit','intake'): raise ValueError('Unknown pipeline')
    clause="audit_id IS NOT NULL" if mode=='audit' else "origin='intake demo' AND state!='scanned'"
    limit=max(1,min(500,int(limit)))
    filters=[]; params=[]
    if search:
        filters.append('instr(lower(order_id),?)>0'); params.append(search.strip().lower())
    if state:
        filters.append('state=?'); params.append(state)
    where=clause+(' AND '+' AND '.join(filters) if filters else '')
    with closing(ledger.connect()) as c:
        counts=dict(c.execute(f'SELECT state, COUNT(*) FROM demo_jobs WHERE {clause} GROUP BY state'))
        rows=[dict(r) for r in c.execute(f'SELECT * FROM demo_jobs WHERE {where} ORDER BY rowid DESC LIMIT ?', (*params,limit))]
        pending=c.execute("SELECT COUNT(*) FROM demo_jobs WHERE state='awaiting audit'").fetchone()[0]
    return rows,counts,pending

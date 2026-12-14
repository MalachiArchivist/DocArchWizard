"""Bounded synthetic workflow plans. No live LIMS or model-generated code."""
import json
import re
from collections import Counter
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

SCENARIOS = ('clean', 'transcription error', 'missing date', 'uncertain sample')
BATCH_LIMIT = 20
BATCH_TOOLS = ('load_demo_batch', 'audit_queue', 'load_and_audit_demos', 'load_if_empty_and_audit', 'run_demo_intake')


def requested_tool(question, context='general', history=(), ledger=None):
    """Conservative intent recognition; only a proposal, never authorization."""
    if context != 'general': return None
    q = question.lower().strip().replace('’', "'")
    if re.search(r"\b(?:not|never|don't|dont|without|how|why|what if|explain|would|could|should|whether|hypothetically)\b", q): return None
    if re.search(r'\b(?:correct|fix|delete|remove|commit|update|modify|change|all historical|re-?audit)\b',q): return None
    if re.search(r'\bdemo-[a-z0-9-]+\b',q): return None
    create = r'\b(?:load|create|generate|add|seed|make|prepare|stage)\b'
    demo = r'\b(?:demos?|synthetic|mock|fictional)\b'
    load = bool(re.search(create,q) and re.search(demo,q))
    # Resolve short references using only the latest user turn in this conversation.
    if re.fullmatch(r'(?:please )?(?:make|create|generate|load) (?:some )?(?:synthetic|demo) ones[.!]?',q):
        prior=next((r.get('message','') for r in reversed(list(history)) if r.get('role')=='user' and r.get('context')==context),'')
        load=bool(re.search(r'\b(?:cocs?|chains? of custod(?:y|ies)|documents?|records?|demos?)\b',prior,re.I))
    audit=bool(re.search(r'\b(?:run|perform|start|execute|do|process)\b.{0,45}\b(?:qa(?:/qc)?|qc|audits?|quality control|quality verification)\b',q) or re.search(r'\brun (?:them|the demos) through\b',q))
    conditional=bool(re.search(r'\b(?:if|unless|only when)\b',q))
    if not conditional and re.search(r'\b(?:do|run|start|perform)\b.{0,40}\bsynthetic intake workflow\b',q): return 'run_demo_intake'
    if load and audit:
        if conditional:
            if re.search(r'\bunless\b',q): return None
            if not re.search(r"\b(?:none|no (?:files|records|documents|work orders)|(?:isn.t|isnt|is not) (?:one|any)|empty)\b",q) or ledger is None: return None
            from .workflows import Workflows
            return 'audit_queue' if Workflows(ledger).jobs('awaiting audit',limit=1) else 'load_if_empty_and_audit'
        return 'load_and_audit_demos'
    if load and not conditional: return 'load_demo_batch'
    if audit and not conditional and re.search(r'\b(?:queue|pending|awaiting|all|batch)\b',q): return 'audit_queue'
    return None


def prepare_plan(workflow, tool, single_snapshot):
    if tool not in BATCH_TOOLS: raise ValueError('Unknown batch tool')
    if tool == 'audit_queue':
        rows = workflow.jobs('awaiting audit',limit=BATCH_LIMIT+1)
        if not rows: raise ValueError('No records await QA/QC. Load synthetic demo documents first.')
        if len(rows)>BATCH_LIMIT: raise ValueError('Queue exceeds 20 records; audit individual jobs or use the QA/QC workspace.')
        jobs = [single_snapshot({'tool':'audit_job','job_id':r['id']}) for r in rows]
        return {'tool':tool,'order_id':f'{len(jobs)} existing work orders','jobs':jobs,'scenarios':[]}
    if tool=='load_if_empty_and_audit' and workflow.jobs('awaiting audit',limit=1): raise ValueError('Pending queue is no longer empty; request a new audit.')
    return {'tool':tool,'order_id':'4 new synthetic work orders','jobs':[],'scenarios':list(SCENARIOS)}


def describe(plan):
    tool=plan['tool']
    if tool=='audit_queue':
        return 'Independently audit these exact existing work orders:\n'+'\n'.join(f"{j['order_id']} (revision {j['revision']})" for j in plan['jobs'])+'\nNo mock LIMS fields will change.'
    if tool=='run_demo_intake': return 'Run synthetic intake on four new COCs; invalid or uncertain inputs will be held. No new QA/QC audit or live LIMS write.'
    if tool=='load_if_empty_and_audit': return 'Only if the pending audit queue is still empty, create and independently audit four synthetic historical records. Otherwise reject and request fresh approval.'
    return ('Create four new historical synthetic COCs and mock LIMS records: '+', '.join(plan['scenarios'])+'.\n'+('Independently audit only those four new records. Existing records will not change.' if tool=='load_and_audit_demos' else 'Leave all four awaiting QA/QC. Existing records will not change.'))


def execute_plan(workflow, plan, request_id, reviewer):
    """All database changes and final operation receipt commit together.

    Evidence blobs written before the transaction may remain on failure; never delete them.
    """
    tool=plan['tool']; ledger=workflow.ledger
    created=[]
    if tool in ('load_demo_batch','load_and_audit_demos','load_if_empty_and_audit','run_demo_intake'):
        if plan['scenarios']!=list(SCENARIOS) or plan['jobs']: raise ValueError('Invalid demo plan')
        for scenario in SCENARIOS:
            key=uuid4().hex; order='DEMO-'+key.upper()
            doc={'kind':'DOC-SYNTHETIC-1','order_id':order,'sample_id':'SYN-'+key[:10].upper(), 'collection_date':'' if scenario=='missing date' else '2026-12-12','uncertain':scenario=='uncertain sample'}
            with TemporaryDirectory() as tmp:
                path=Path(tmp)/'synthetic-coc.txt'; path.write_text(json.dumps(doc,indent=2),encoding='utf-8'); digest=ledger.preserve(path)
            record={k:doc[k] for k in ('sample_id','collection_date')}
            if scenario=='transcription error': record['collection_date']='2026-12-11'
            held=tool=='run_demo_intake' and (not doc['collection_date'] or doc['uncertain'])
            created.append({'id':key,'order_id':order,'digest':digest,'state':'intake review' if held else 'awaiting audit','record':None if held else json.dumps(record),'revision':1,'audit_id':None,'origin':'intake demo' if tool=='run_demo_intake' else 'historical demo'})
    elif tool!='audit_queue' or not 1<=len(plan['jobs'])<=BATCH_LIMIT or plan['scenarios']:
        raise ValueError('Invalid batch plan')
    results=[]
    with closing(ledger.connect()) as c,c:
        c.execute('BEGIN IMMEDIATE')
        if tool=='load_if_empty_and_audit' and c.execute("SELECT 1 FROM demo_jobs WHERE state='awaiting audit' LIMIT 1").fetchone(): raise ValueError('Pending queue is no longer empty; request a new audit.')
        if tool=='audit_queue':
            jobs=[]
            for snap in plan['jobs']:
                row=c.execute('SELECT * FROM demo_jobs WHERE id=?',(snap['job_id'],)).fetchone()
                if row is None: raise ValueError('Authorized job no longer exists')
                job=dict(row); workflow._check_snapshot(job,snap)
                if job['state']!='awaiting audit': raise ValueError('Authorized job is not awaiting audit')
                jobs.append(job)
        else:
            jobs=created
            for job in jobs:
                workflow.original(job)
                c.execute('INSERT INTO demo_jobs(id,digest,order_id,state,record,revision,origin) VALUES(:id,:digest,:order_id,:state,:record,:revision,:origin)',job)
        for job in jobs:
            aid=None; findings=[]; state=job['state']
            if tool not in ('load_demo_batch','run_demo_intake'):
                audit=workflow.evaluate(job,json.loads(job['record']))
                aid=workflow._save(c,job,audit,{'workflow':'agent batch independent QA/QC demo','job_id':job['id'],'revision':job['revision'],'reference':'local mock LIMS','agent_request':request_id,'reviewer':reviewer})
                state='registered' if audit.clean else 'qa review'
                c.execute('UPDATE demo_jobs SET audit_id=?,state=? WHERE id=?',(aid,state,job['id']))
                findings=[{'field':f.field,'state':f.state.value,'observed':f.observed,'reference':f.reference} for f in audit.findings if f.state.value!='match']
            results.append({'job_id':job['id'],'order_id':job['order_id'],'state':state,'audit_id':aid,'findings':findings})
        result={'state':'completed','tool':tool,'created':len(created),'counts':dict(Counter(j['state'] for j in results)),'jobs':results}
        cur=c.execute("UPDATE agent_actions SET state='completed',result=? WHERE id=? AND state='executing'",(json.dumps(result),request_id))
        if cur.rowcount!=1: raise RuntimeError('Operation receipt missing; rolled back batch')
    return result


def result_text(result):
    lines=[f"Created {result['created']} new synthetic work orders. Processed {len(result['jobs'])} records: "+', '.join(f'{n} {s}' for s,n in sorted(result['counts'].items()))+'.']
    for j in result['jobs']:
        lines.append(f"{j['order_id']} — {j['state']}"+(f" [audit:{j['audit_id']}]" if j['audit_id'] else ''))
        for f in j['findings']:
            lines.append(f"  {f['field']}: {f['state']} (COC {f['observed']!r}; mock LIMS {f['reference']!r})")
    lines.append('Synthetic data only. No real Element records or corrections were modified.')
    summary=[f"Processed {len(result['jobs'])} work orders ({result['created']} newly created)."]
    labels={'qa review':'Need QA/QC review','intake review':'Need intake review','registered':'Registered','awaiting audit':'Awaiting audit'}
    summary.extend(f'{labels.get(state,state)}: {n}' for state,n in sorted(result['counts'].items()))
    summary.append('Synthetic data only. No live Element records modified.')
    return '\n\n'.join(summary)+'\n\n--- Audit details ---\n\n'+'\n'.join(lines)

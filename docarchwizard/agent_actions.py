"""Narrow operation gateway. Model output proposes; a human explicitly executes.

Only synthetic workflow records can be mutated by this prototype. No generic
SQL, shell, filesystem, network, or live LIMS tool is exposed to the model.
"""
import json
import re
from contextlib import closing
from .store import now
from .workflows import Workflows
from .batch_tools import BATCH_TOOLS, prepare_plan, execute_plan

TOOLS = ('audit_job', 'correct_job')
SCHEMA = '''CREATE TABLE IF NOT EXISTS agent_actions (
 id INTEGER PRIMARY KEY, created TEXT NOT NULL, tool TEXT NOT NULL,
 snapshot TEXT NOT NULL, state TEXT NOT NULL, actor TEXT NOT NULL DEFAULT '',
 decided TEXT, result TEXT NOT NULL DEFAULT '');'''


def parse_reply(reply):
    """Optional strict action envelope. Ordinary text is never executable."""
    text = reply.strip()
    if text.startswith('```json') and text.endswith('```'):
        text = text[7:-3].strip()
    try:
        data = json.loads(text)
    except (ValueError, TypeError):
        return reply, None
    if not isinstance(data, dict) or set(data) != {'reply', 'action'}:
        return reply, None
    message = data['reply']
    if not isinstance(message, str) or not message.strip() or len(message)>16000:
        raise ValueError('Invalid agent reply envelope.')
    action = data['action']
    if action is not None:
        validate_action(action)
    return message.strip(), action


def validate_action(action):
    if isinstance(action,dict) and set(action)=={'tool'} and action['tool'] in BATCH_TOOLS: return
    if (not isinstance(action, dict) or set(action) != {'tool','job_id'}
            or action['tool'] not in TOOLS or not isinstance(action['job_id'],str)
            or not re.fullmatch(r'[0-9a-f]{32}',action['job_id'])):
        raise ValueError('Unsupported or malformed agent action. Nothing executed.')


def job_context(ledger):
    """Bounded current synthetic workflow inventory; never expose arbitrary SQL."""
    workflow = Workflows(ledger)
    with closing(ledger.connect()) as c:
        counts = {r[0]:r[1] for r in c.execute('SELECT state,COUNT(*) FROM demo_jobs GROUP BY state')}
    jobs = []
    for row in workflow.jobs(limit=30):
        jobs.append({k:row[k] for k in ('id','order_id','state','revision','audit_id','origin')})
    return {'source':'local synthetic workflow queue', 'counts':counts,
            'recent_jobs':jobs, 'limit':30, 'total':sum(counts.values())}


class ActionGateway:
    def __init__(self, ledger):
        self.ledger=ledger; self.workflow=Workflows(ledger)
        with closing(ledger.connect()) as c,c:
            c.executescript(SCHEMA)
            if 'session' not in {r['name'] for r in c.execute('PRAGMA table_info(agent_actions)')}:
                c.execute("ALTER TABLE agent_actions ADD COLUMN session TEXT NOT NULL DEFAULT ''")
            c.execute('CREATE INDEX IF NOT EXISTS agent_action_session ON agent_actions(session,id)')

    def snapshot(self, action):
        validate_action(action)
        if action['tool'] in BATCH_TOOLS: return prepare_plan(self.workflow,action['tool'],self.snapshot)
        job=self.workflow.get(action['job_id']); tool=action['tool']
        if tool=='audit_job':
            if job['state']!='awaiting audit': raise ValueError('Job is not awaiting QA/QC.')
            self.workflow.original(job)
            changes={}
        else:
            job, proposed=self.workflow.proposals(job['id'])
            changes={f.field:f.observed for f in proposed}
            if not changes: raise ValueError('No evidence-supported correction is available.')
        return {'tool':tool,'job_id':job['id'],'order_id':job['order_id'],
                'state':job['state'],'revision':job['revision'],'digest':job['digest'],
                'audit_id':job['audit_id'],'before':json.loads(job['record']), 'changes':changes}

    def propose(self, action, session=""):
        if not isinstance(session,str) or len(session)>64: raise ValueError("Invalid operation conversation")
        snap=self.snapshot(action)
        with closing(self.ledger.connect()) as c,c:
            return c.execute('INSERT INTO agent_actions(created,tool,snapshot,state,session) VALUES(?,?,?,?,?)',
                             (now(),snap['tool'],json.dumps(snap,sort_keys=True),'pending',session)).lastrowid

    def get(self, request_id):
        with closing(self.ledger.connect()) as c:
            row=c.execute('SELECT * FROM agent_actions WHERE id=?',(request_id,)).fetchone()
            if row is None: raise ValueError('Unknown action request.')
            result=dict(row); result['snapshot']=json.loads(result['snapshot']); return result

    def pending(self):
        with closing(self.ledger.connect()) as c:
            return [r[0] for r in c.execute("SELECT id FROM agent_actions WHERE state='pending' ORDER BY id DESC LIMIT 100")]

    def deny(self, request_id, actor):
        self._claim(request_id, actor, 'denied')

    def _claim(self, request_id, actor, state):
        if not isinstance(actor,str) or not actor.strip() or len(actor)>128:
            raise ValueError('A reviewer name is required (prototype identity is not authenticated).')
        with closing(self.ledger.connect()) as c,c:
            cur=c.execute("UPDATE agent_actions SET state=?,actor=?,decided=? WHERE id=? AND state='pending'",
                          (state,actor.strip(),now(),request_id))
            if cur.rowcount!=1: raise ValueError('Action has already been decided; no replay permitted.')

    def execute(self, request_id, actor, *, confirmed=False):
        if confirmed is not True: raise ValueError('Explicit operation-specific approval required.')
        row=self.get(request_id); snap=row['snapshot']
        # Consume authorization before execution. A crash leaves an executing entry
        # for human inspection, never an automatically retried operation.
        self._claim(request_id,actor,'executing')
        try:
            if snap['tool'] in BATCH_TOOLS:
                return execute_plan(self.workflow,snap,request_id,actor.strip())
            current=self.snapshot({'tool':snap['tool'],'job_id':snap['job_id']})
            if current!=snap: raise ValueError('Record changed since proposal; request a new review.')
            if snap['tool']=='audit_job':
                job=self.workflow.audit(snap['job_id'], expected_revision=snap['revision'],
                                        expected_snapshot=snap, agent_request=request_id, reviewer=actor.strip())
            else:
                job=self.workflow.correct(snap['job_id'],snap['revision'],actor.strip(),snap['changes'],
                                          expected_snapshot=snap,agent_request=request_id)
            result={'job_id':job['id'],'state':job['state'],'audit_id':job['audit_id'],'revision':job['revision']}
        except Exception as exc:
            self._finish(request_id,'failed',str(exc)); raise
        # If writing this status fails after the operation committed, the durable
        # executing entry and workflow provenance remain; do not auto-retry.
        self._finish(request_id,'completed',json.dumps(result)); return result

    def _finish(self, request_id,state,result):
        with closing(self.ledger.connect()) as c,c:
            cur=c.execute("UPDATE agent_actions SET state=?,result=? WHERE id=? AND state='executing'",
                          (state,result[:4000],request_id))
            if cur.rowcount!=1: raise RuntimeError('Action ledger changed; inspect workflow before retrying.')

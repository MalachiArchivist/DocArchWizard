"""Independent synthetic intake and QA/QC workflows. Never connects to Element.

The mock record, queue and correction event are stored in the same SQLite database.
Original evidence is reread and verified for each audit; no intake transcription is reused.
"""
import json
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4
from .engine import Evidence, compare, MockOrders, State, valid_date
from .store import now

SCHEMA = '''
CREATE TABLE IF NOT EXISTS demo_jobs (
 id TEXT PRIMARY KEY, digest TEXT NOT NULL, order_id TEXT NOT NULL UNIQUE,
 state TEXT NOT NULL, record TEXT, revision INTEGER NOT NULL DEFAULT 0,
 audit_id INTEGER REFERENCES audits(id), origin TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS demo_corrections (
 id INTEGER PRIMARY KEY, job_id TEXT NOT NULL REFERENCES demo_jobs(id),
 created TEXT NOT NULL, reviewer TEXT NOT NULL, before_record TEXT NOT NULL,
 after_record TEXT NOT NULL, audit_id INTEGER NOT NULL REFERENCES audits(id),
 verified_audit_id INTEGER NOT NULL REFERENCES audits(id));
'''

class Workflows:
    def __init__(self, ledger):
        self.ledger = ledger
        with closing(ledger.connect()) as c, c: c.executescript(SCHEMA)

    def get(self, job_id):
        with closing(self.ledger.connect()) as c:
            row = c.execute('SELECT * FROM demo_jobs WHERE id=?', (job_id,)).fetchone()
            if row is None: raise ValueError('Unknown synthetic job')
            return dict(row)

    def jobs(self, state=None, limit=100):
        with closing(self.ledger.connect()) as c:
            if state:
                rows = c.execute('SELECT * FROM demo_jobs WHERE state=? ORDER BY rowid DESC LIMIT ?', (state,limit))
            else:
                rows = c.execute('SELECT * FROM demo_jobs ORDER BY rowid DESC LIMIT ?', (limit,))
            return [dict(r) for r in rows]

    def original(self, job):
        digest=job['digest']
        if not self.ledger.verify(digest): raise ValueError('Original evidence failed integrity verification')
        # Only internally generated synthetic JSON-shaped text evidence is accepted.
        with (self.ledger.evidence / digest).open('rb') as f: raw=f.read(8193)
        if len(raw)>8192: raise ValueError('Unexpected synthetic evidence size')
        d=json.loads(raw)
        if d.get('kind')!='DOC-SYNTHETIC-1' or d.get('order_id')!=job['order_id']:
            raise ValueError('Original identity mismatch')
        return d

    def acquire(self, scenario, *, historical=False):
        if scenario not in ('clean','transcription error','missing date','uncertain sample'):
            raise ValueError('Unknown scenario')
        job_id=uuid4().hex; order='DEMO-'+job_id.upper()
        original={'kind':'DOC-SYNTHETIC-1','order_id':order,'sample_id':'SYN-'+job_id[:10].upper(),
                  'collection_date':'' if scenario=='missing date' else '2026-12-12',
                  'uncertain':scenario=='uncertain sample'}
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/'synthetic-coc.txt'; path.write_text(json.dumps(original,indent=2),encoding='utf-8')
            digest=self.ledger.preserve(path)
        with closing(self.ledger.connect()) as c,c:
            c.execute('INSERT INTO demo_jobs(id,digest,order_id,state,origin) VALUES(?,?,?,?,?)',
                      (job_id,digest,order,'scanned','historical demo' if historical else 'intake demo'))
        # Deliberately introduce a synthetic historical/intake transcription error to demonstrate independence.
        self.populate(job_id, simulate_error=scenario=='transcription error', historical=historical)
        return self.get(job_id)

    def populate(self, job_id, *, simulate_error=False, historical=False):
        job=self.get(job_id); d=self.original(job)
        record={k:d[k] for k in ('sample_id','collection_date')}
        if simulate_error: record['collection_date']='2026-12-11'
        ready=bool(record['sample_id'] and valid_date(record['collection_date']) and not d['uncertain'])
        # Historical records may already contain errors. New intake holds invalid/uncertain inputs.
        state='awaiting audit' if ready or historical else 'intake review'
        with closing(self.ledger.connect()) as c,c:
            cur=c.execute('UPDATE demo_jobs SET record=?,state=?,revision=1 WHERE id=? AND state=\'scanned\'',
                          (json.dumps(record) if ready or historical else None,state,job_id))
            if cur.rowcount!=1: raise ValueError('Job already processed')

    def evaluate(self, job, record):
        d=self.original(job)
        return compare([d['order_id']],job['order_id'],{
            'sample_id':Evidence(d['sample_id'],d['uncertain'],'independent synthetic original'),
            'collection_date':Evidence(d['collection_date'],False,'independent synthetic original')},
            MockOrders({job['order_id']:record}))

    @staticmethod
    def _save(c, job, audit, provenance):
        payload=audit.to_dict(); payload['provenance']=provenance
        return c.execute('INSERT INTO audits(created,digest,source_name,payload) VALUES(?,?,?,?)',
                         (now(),job['digest'],'synthetic-coc.txt',json.dumps(payload))).lastrowid

    @staticmethod
    def _check_snapshot(job, snapshot):
        if snapshot is None: return
        for key in ('job_id','order_id','state','revision','digest','audit_id'):
            actual=job['id' if key=='job_id' else key]
            if actual!=snapshot[key]: raise ValueError('Authorized record changed.')
        if json.loads(job['record'])!=snapshot['before']: raise ValueError('Authorized record values changed.')

    def audit(self, job_id, *, expected_revision=None, expected_snapshot=None, agent_request=None, reviewer=None):
        with closing(self.ledger.connect()) as c,c:
            c.execute('BEGIN IMMEDIATE')
            row=c.execute('SELECT * FROM demo_jobs WHERE id=?',(job_id,)).fetchone()
            if row is None or row['state']!='awaiting audit': raise ValueError('Job is not awaiting QA/QC')
            job=dict(row)
            if expected_revision is not None and job['revision']!=expected_revision: raise ValueError('Stale audit request')
            self._check_snapshot(job,expected_snapshot)
            record=json.loads(job['record']); audit=self.evaluate(job,record)
            aid=self._save(c,job,audit,{'workflow':'independent QA/QC demo','job_id':job_id,'revision':job['revision'],'reference':'local mock LIMS',**({'agent_request':agent_request,'reviewer':reviewer} if agent_request is not None else {})})
            c.execute('UPDATE demo_jobs SET audit_id=?,state=? WHERE id=?',(aid,'registered' if audit.clean else 'qa review',job_id))
        return self.get(job_id)

    def proposals(self, job_id):
        job=self.get(job_id)
        if job['state']!='qa review': return job,[]
        audit=self.evaluate(job,json.loads(job['record']))
        # Never infer missing or uncertain original values, and never auto-correct identity.
        proposed=[f for f in audit.findings if f.field=='collection_date' and f.state==State.MISMATCH and valid_date(f.observed)]
        return job,proposed

    def correct(self, job_id, revision, reviewer, changes, *, expected_snapshot=None, agent_request=None):
        if not reviewer.strip() or not changes: raise ValueError('Reviewer and explicit corrections required')
        with closing(self.ledger.connect()) as c,c:
            c.execute('BEGIN IMMEDIATE')
            row=c.execute('SELECT * FROM demo_jobs WHERE id=?',(job_id,)).fetchone()
            if row is None or row['state']!='qa review' or row['revision']!=revision: raise ValueError('Stale or ineligible correction')
            job=dict(row); self._check_snapshot(job,expected_snapshot); before=json.loads(job['record']); audit=self.evaluate(job,before)
            allowed={f.field:f.observed for f in audit.findings if f.field=='collection_date' and f.state==State.MISMATCH and valid_date(f.observed)}
            if any(k not in allowed or allowed[k]!=v for k,v in changes.items()): raise ValueError('Correction is not supported by original evidence')
            after={**before,**changes}; new_revision=revision+1
            c.execute('UPDATE demo_jobs SET record=?,revision=? WHERE id=?',(json.dumps(after),new_revision,job_id))
            # Read back persisted mock values in transaction, then independently re-evaluate evidence.
            reread=json.loads(c.execute('SELECT record FROM demo_jobs WHERE id=?',(job_id,)).fetchone()[0]); verified=self.evaluate(job,reread)
            aid=self._save(c,job,verified,{'workflow':'post-correction verification','job_id':job_id,'revision':new_revision,'reference':'local mock LIMS',**({'agent_request':agent_request,'reviewer':reviewer} if agent_request is not None else {})})
            c.execute('INSERT INTO demo_corrections(job_id,created,reviewer,before_record,after_record,audit_id,verified_audit_id) VALUES(?,?,?,?,?,?,?)',
                      (job_id,now(),reviewer.strip(),json.dumps(before),json.dumps(reread),job['audit_id'],aid))
            c.execute('UPDATE demo_jobs SET audit_id=?,state=? WHERE id=?',(aid,'registered' if verified.clean else 'qa review',job_id))
        return self.get(job_id)

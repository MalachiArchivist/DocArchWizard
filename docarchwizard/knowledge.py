"""Versioned local document knowledge; no AI or production activation implied."""
import json
import math
import re
from contextlib import closing
from uuid import uuid4
from .store import now

SCHEMA = '''
CREATE TABLE IF NOT EXISTS knowledge_versions (
 profile TEXT NOT NULL, version INTEGER NOT NULL, name TEXT NOT NULL,
 digest TEXT NOT NULL, filename TEXT NOT NULL, payload TEXT NOT NULL,
 created TEXT NOT NULL, PRIMARY KEY(profile,version));
CREATE TABLE IF NOT EXISTS knowledge_events (
 id INTEGER PRIMARY KEY, profile TEXT NOT NULL, version INTEGER NOT NULL,
 action TEXT NOT NULL, actor TEXT NOT NULL, note TEXT NOT NULL, created TEXT NOT NULL,
 FOREIGN KEY(profile,version) REFERENCES knowledge_versions(profile,version));
CREATE TABLE IF NOT EXISTS knowledge_active (
 profile TEXT PRIMARY KEY, version INTEGER NOT NULL,
 FOREIGN KEY(profile,version) REFERENCES knowledge_versions(profile,version));
'''
KEY = re.compile(r'[a-z][a-z0-9_]{0,63}\Z')
MODES = ('required','optional','prohibited')

def validate(data):
    if not isinstance(data,dict): raise ValueError('Profile must be an object')
    fields=data.get('fields',[]); rules=data.get('rules',[])
    if not isinstance(fields,list) or not isinstance(rules,list) or len(fields)>100 or len(rules)>200:
        raise ValueError('Maximum 100 fields and 200 rules per profile')
    keys=set()
    for f in fields:
        key=f.get('key','')
        if not isinstance(key,str) or not KEY.fullmatch(key) or key in keys: raise ValueError('Unique lowercase field keys required')
        keys.add(key)
        if not isinstance(f.get('label'),str) or not f['label'].strip(): raise ValueError('Field label required')
        if type(f.get('page')) is not int or not 1<=f['page']<=100: raise ValueError('Page must be 1–100')
        rect=f.get('rect')
        if not isinstance(rect,list) or len(rect)!=4 or any(type(n) not in (float,int) or not math.isfinite(n) for n in rect): raise ValueError('Invalid region')
        x,y,w,h=rect
        if min(x,y)<0 or min(w,h)<=0 or x+w>1.0000001 or y+h>1.0000001: raise ValueError('Region must fit normalized page')
    seen=set()
    for r in rules:
        field=r.get('field'); mode=r.get('mode'); cond=r.get('when')
        if field not in keys or mode not in MODES: raise ValueError('Rule refers to unknown field or mode')
        if not isinstance(r.get('source'),str) or not r['source'].strip(): raise ValueError('Rule source required')
        if cond is not None:
            if not isinstance(cond,dict) or cond.get('field') not in keys or not isinstance(cond.get('equals'),str) or not cond['equals'].strip(): raise ValueError('Exception requires a known context field and exact nonblank value')
            signature=(field,cond['field'],cond['equals'])
        else: signature=(field,None,None)
        if signature in seen: raise ValueError('Duplicate or conflicting rule condition')
        seen.add(signature)
    instructions=data.get('instructions','')
    if not isinstance(instructions,str) or len(instructions)>20000: raise ValueError('Instructions exceed limit')
    if len(json.dumps(data))>256000: raise ValueError('Profile exceeds size limit')

def evaluate(data, values, uncertain=()):
    """Exact conditions only. Missing/uncertain context never grants an exception."""
    validate(data); uncertain=set(uncertain); findings=[]
    for field in data['fields']:
        key=field['key']; value=values.get(key,''); relevant=[r for r in data['rules'] if r['field']==key]
        base=[r for r in relevant if r.get('when') is None]
        conditional=[r for r in relevant if r.get('when') is not None]
        unknown=[r for r in conditional if r['when']['field'] in uncertain or not str(values.get(r['when']['field'],'')).strip()]
        matched=[r for r in conditional if r not in unknown and values.get(r['when']['field'])==r['when']['equals']]
        chosen=matched or base
        mode=chosen[0]['mode'] if chosen else None
        if key in uncertain: state='review'; reason='Uncertain transcription'
        elif unknown: state='review'; reason='Exception context missing or uncertain'
        elif len({r['mode'] for r in chosen})>1: state='review'; reason='Conflicting applicable exceptions'
        elif mode is None: state='review'; reason='No approved requirement configured'
        elif mode=='required' and not str(value).strip(): state='missing'; reason='Required value missing'
        elif mode=='prohibited' and str(value).strip(): state='invalid'; reason='Prohibited value present'
        else: state='pass'; reason='Presence rule satisfied (not a LIMS comparison)'
        findings.append(dict(field=key,state=state,reason=reason,mode=mode,sources=[r['source'] for r in chosen]))
    return findings

class Knowledge:
    def __init__(self,ledger):
        self.ledger=ledger
        with closing(ledger.connect()) as c,c: c.executescript(SCHEMA)
    def save(self,name,data,*,template=None,profile=None,base_version=None):
        name=name.strip()
        if not name or len(name)>120: raise ValueError('Profile name required (max 120 characters)')
        validate(data)
        if template:
            from pathlib import Path
            if Path(template).suffix.lower() not in ('.pdf','.png','.jpg','.jpeg'): raise ValueError('Choose a PDF or image template')
            digest=self.ledger.preserve(template); filename=Path(template).name
        elif profile:
            old=self.get(profile,base_version); digest=old['digest']; filename=old['filename']
        else: raise ValueError('Blank template required')
        if not self.ledger.verify(digest): raise ValueError('Template integrity failed')
        profile=profile or uuid4().hex
        with closing(self.ledger.connect()) as c,c:
            c.execute('BEGIN IMMEDIATE')
            version=c.execute('SELECT COALESCE(MAX(version),0)+1 FROM knowledge_versions WHERE profile=?',(profile,)).fetchone()[0]
            c.execute('INSERT INTO knowledge_versions VALUES(?,?,?,?,?,?,?)',(profile,version,name,digest,filename,json.dumps(data),now()))
        return profile,version
    def get(self,profile,version=None):
        with closing(self.ledger.connect()) as c:
            row=c.execute('SELECT * FROM knowledge_versions WHERE profile=? AND (? IS NULL OR version=?) ORDER BY version DESC LIMIT 1',(profile,version,version)).fetchone()
        if row is None: raise ValueError('Unknown profile/version')
        out=dict(row); out['data']=json.loads(out.pop('payload')); return out
    def profiles(self):
        with closing(self.ledger.connect()) as c:
            return [dict(r) for r in c.execute('SELECT v.profile,v.name,v.version,a.version AS active FROM knowledge_versions v LEFT JOIN knowledge_active a ON a.profile=v.profile WHERE v.version=(SELECT MAX(x.version) FROM knowledge_versions x WHERE x.profile=v.profile) ORDER BY v.name LIMIT 200')]
    def versions(self,profile):
        with closing(self.ledger.connect()) as c: return [r[0] for r in c.execute('SELECT version FROM knowledge_versions WHERE profile=? ORDER BY version DESC',(profile,))]
    def activate(self,profile,version,actor,note):
        """Explicit local manual approval; not authenticated or production qualified."""
        if not actor.strip() or not note.strip(): raise ValueError('Reviewer and qualification note required')
        row=self.get(profile,version); data=row['data']; validate(data)
        if not data['fields'] or not self.ledger.verify(row['digest']): raise ValueError('Mapped fields and verified template required')
        if any(not any(r['field']==f['key'] and r.get('when') is None for r in data['rules']) for f in data['fields']): raise ValueError('Every field needs a default rule before activation')
        with closing(self.ledger.connect()) as c,c:
            c.execute('BEGIN IMMEDIATE')
            c.execute('INSERT INTO knowledge_events(profile,version,action,actor,note,created) VALUES(?,?,?,?,?,?)',(profile,version,'activate',actor.strip(),note.strip(),now()))
            c.execute('INSERT INTO knowledge_active VALUES(?,?) ON CONFLICT(profile) DO UPDATE SET version=excluded.version',(profile,version))
    def test(self,profile,version,values,uncertain=()):
        row=self.get(profile,version)
        if not self.ledger.verify(row['digest']): raise ValueError('Template integrity failed')
        return evaluate(row['data'],values,uncertain)

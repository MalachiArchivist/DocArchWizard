"""Reusable, typed capability metadata and host-owned navigation targets.

The model never supplies file paths, widget names, callbacks or permission grants.
Each application registers its own capabilities; availability is checked at use.
"""
from dataclasses import dataclass
import re
from contextlib import closing


@dataclass(frozen=True)
class Capability:
    key: str
    label: str
    scope: str = 'read'
    page: str = ''
    aliases: tuple = ()
    development: bool = False
    administrator: bool = False


class Registry:
    def __init__(self, capabilities, *, development=False, administrator=False):
        self.entries = {c.key: c for c in capabilities}
        self.development = development
        self.administrator = administrator

    def get(self, key):
        c = self.entries.get(key)
        if c is None or (c.development and not self.development) or (c.administrator and not self.administrator):
            raise ValueError('Capability is not available in this workspace or role.')
        return c

    def available(self):
        result = []
        for key in self.entries:
            try: result.append(self.get(key))
            except ValueError: pass
        return result


CAPABILITIES = (
    Capability('scanner', 'Document Scanner', page='Document Scanner', aliases=('scanner','document scanner','ocr')),
    Capability('overview', 'Overview', page='Overview', aliases=('dashboard','overview')),
    Capability('intake', 'Live Intake', page='Live Intake', aliases=('intake','live intake','intake pipeline')),
    Capability('qa', 'QA/QC Pipeline', page='QA/QC Pipeline', aliases=('qa/qc','qa','qc','qa/qc pipeline','audit queue')),
    Capability('corrections', 'Corrections', page='Corrections', aliases=('corrections','review queue','flagged records')),
    Capability('manual_review', 'QA/QC Review', page='QA/QC Review', aliases=('qa/qc review','manual review')),
    Capability('history', 'Audit History', page='Audit History', aliases=('audit history','history')),
    Capability('studio', 'Agent Studio', page='Agent Studio', aliases=('agent studio','company knowledge','laboratory rules','document profiles'), administrator=True),
    Capability('finance','Finance & ROI',page='Finance & ROI',aliases=('finance','finance & roi','financial statistics','roi'),administrator=True),
    Capability('settings', 'Settings', page='Settings', aliases=('settings','preferences')),
    Capability('chat', 'The DocArchWizard', page='The DocArchWizard', aliases=('chat','the docarchwizard')),
    Capability('simulator', 'Synthetic Laboratory', page='Synthetic Laboratory', aliases=('synthetic laboratory','simulator','demo generator'), development=True),
    Capability('qualification', 'Work Order Qualification', page='Work Order Qualification', aliases=('work order qualification',), development=True),
    Capability('record', 'Open work order'),
    Capability('evidence', 'Inspect original COC'),
    Capability('saved_audit', 'Open saved audit'),
    Capability('audit_job','Audit one work order',scope='approval',development=True),
    Capability('correct_job','Correct one work order',scope='approval',development=True),
    Capability('load_demo_batch','Load four basic synthetic records',scope='approval',development=True),
    Capability('audit_queue','Audit pending synthetic queue',scope='approval',development=True),
    Capability('load_and_audit_demos','Load and audit basic demos',scope='approval',development=True),
    Capability('load_if_empty_and_audit','Conditionally load and audit demos',scope='approval',development=True),
    Capability('run_demo_intake','Run synthetic intake',scope='approval',development=True),
)


def registry(development=False, administrator=False):
    return Registry(CAPABILITIES, development=development, administrator=administrator)


def link(key, label, target=None):
    return {'key':key,'label':label,'target':target}


def resolve_link(ledger, reg, item):
    """Resolve persisted host links again at click time; fail closed."""
    if not isinstance(item,dict) or set(item)!={'key','label','target'} or not isinstance(item['key'],str):
        raise ValueError('Invalid navigation target.')
    cap=reg.get(item['key']); target=item['target']
    if cap.scope!='read': raise ValueError('Operation is not a navigation target.')
    if cap.page:
        if target is not None: raise ValueError('Page navigation takes no record identifier.')
        return cap,None
    if cap.key=='saved_audit':
        if type(target) is not int or target<1: raise ValueError('Invalid audit identifier.')
        audit=ledger.get(target)
        if not ledger.verify(audit['digest']): raise ValueError('Saved original evidence does not verify.')
        return cap,audit
    if not isinstance(target,str) or not re.fullmatch(r'[0-9a-f]{32}',target): raise ValueError('Invalid work order identifier.')
    from .workflows import Workflows
    job=Workflows(ledger).get(target)
    if not ledger.verify(job['digest']): raise ValueError('Original evidence does not verify.')
    return cap,job


def navigation_request(question, ledger, reg):
    """Explicit navigation only. Never reinterpret a mutation as navigation."""
    q=question.strip().lower().rstrip('.!?')
    m=re.fullmatch(r'(?:please )?(?:open|show(?: me)?|go to|navigate to|take me to|inspect|view) (?:the )?(.+?)(?: page)?',q)
    if not m:return None
    target=m[1]
    audit=re.fullmatch(r'(?:saved )?audit\s*#?(\d{1,12})',target)
    if audit:
        item=link('saved_audit',f'Open audit #{audit[1]}',int(audit[1]))
        resolve_link(ledger,reg,item); return item
    order=re.fullmatch(r'(?:(original coc|coc|work order|review)(?: for)? )?(demo-[a-z0-9-]+)',target)
    if order:
        from .workflows import Workflows
        Workflows(ledger)
        with closing(ledger.connect()) as c:
            rows=c.execute('SELECT id,order_id FROM demo_jobs WHERE order_id=?',(order[2].upper(),)).fetchall()
        if len(rows)!=1: raise ValueError('Work order not found or not unique. Use its full identifier.')
        key='evidence' if order[1] in ('original coc','coc') else 'record'
        item=link(key,f'{reg.get(key).label}: {rows[0]["order_id"]}',rows[0]['id']); resolve_link(ledger,reg,item); return item
    for cap in reg.entries.values():
        if target in cap.aliases:
            reg.get(cap.key); return link(cap.key,'Open '+cap.label)
    return None


def result_links(ledger, data):
    """Build links from host snapshots, never from generated prose."""
    links=[]
    for job in data.get('jobs',[]):
        audit=job.get('audit') or {}
        if audit.get('integrity')!='verified' or not audit.get('findings'): continue
        links.extend((link('record','Review '+job['order_id'],job['id']),link('evidence','Original COC: '+job['order_id'],job['id']),link('saved_audit',f'Saved audit #{job["audit_id"]}',job['audit_id'])))
    return links[:60]


def operation_request(question, context, prior, ledger, reg):
    """Resolve only explicit, supported operations; authorization stays separate."""
    from .batch_tools import requested_tool
    tool=requested_tool(question,context,prior,ledger)
    if tool:
        reg.get(tool)
        return {'tool':tool}
    q=question.strip().lower().rstrip('.!?')
    match=re.fullmatch(r'(?:please )?(audit|correct|run qa/qc on) (?:work order )?(demo-[a-z0-9-]+)',q)
    if not match:return None
    target=navigation_request('open '+match[2],ledger,reg)
    tool='correct_job' if match[1]=='correct' else 'audit_job'
    reg.get(tool)
    return {'tool':tool,'job_id':target['target']}

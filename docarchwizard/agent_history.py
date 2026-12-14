"""Local conversation and feedback ledger; model replies are advisory."""
from contextlib import closing
from .store import now
import uuid
import json

class AgentHistory:
    def __init__(self,ledger):
        self.ledger=ledger
        with closing(ledger.connect()) as c,c:
            c.executescript('''CREATE TABLE IF NOT EXISTS agent_messages(id INTEGER PRIMARY KEY, created TEXT NOT NULL, context TEXT NOT NULL, message TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS agent_feedback(id INTEGER PRIMARY KEY, created TEXT NOT NULL, audit_id INTEGER NOT NULL REFERENCES audits(id), field TEXT NOT NULL, kind TEXT NOT NULL, scope TEXT NOT NULL, note TEXT NOT NULL, actor TEXT NOT NULL);''')
            columns={r['name'] for r in c.execute('PRAGMA table_info(agent_messages)')}
            if 'role' not in columns: c.execute("ALTER TABLE agent_messages ADD COLUMN role TEXT NOT NULL DEFAULT 'user'")
            if 'model' not in columns: c.execute("ALTER TABLE agent_messages ADD COLUMN model TEXT NOT NULL DEFAULT ''")
            if 'session' not in columns: c.execute("ALTER TABLE agent_messages ADD COLUMN session TEXT NOT NULL DEFAULT 'legacy'")
            if 'operation_id' not in columns: c.execute('ALTER TABLE agent_messages ADD COLUMN operation_id INTEGER')
            if 'links' not in columns: c.execute("ALTER TABLE agent_messages ADD COLUMN links TEXT NOT NULL DEFAULT '[]'")
            c.execute('CREATE INDEX IF NOT EXISTS agent_session ON agent_messages(session,id)')
    @staticmethod
    def new_session(): return uuid.uuid4().hex
    def sessions(self):
        with closing(self.ledger.connect()) as c:
            return [dict(r) for r in c.execute('SELECT session, MAX(created) AS latest, COUNT(*) AS count FROM agent_messages GROUP BY session ORDER BY MAX(id) DESC LIMIT 100')]
    def message(self,text,context='general',role='user',model='',session='legacy',operation_id=None,links=()):
        if not isinstance(session,str) or not session or len(session)>64: raise ValueError('Invalid conversation identity')
        if role not in ('user','assistant') or len(model)>128: raise ValueError('Invalid message provenance')
        if not text.strip() or len(text)>(16000 if role=='assistant' else 8000) or len(context)>200: raise ValueError('Message or context invalid')
        encoded=json.dumps(list(links))
        if len(encoded)>32000: raise ValueError('Too many navigation links')
        with closing(self.ledger.connect()) as c,c:
            c.execute('INSERT INTO agent_messages(created,context,message,role,model,session,operation_id,links) VALUES(?,?,?,?,?,?,?,?)',(now(),context,text.strip(),role,model,session,operation_id,encoded))
    def messages(self,session=None):
        query='SELECT * FROM agent_messages'; params=()
        if session is not None: query+=' WHERE session=?'; params=(session,)
        with closing(self.ledger.connect()) as c: return [dict(r) for r in c.execute(query+' ORDER BY id DESC LIMIT 100',params)][::-1]
    def feedback(self,audit_id,field,kind,scope,note,actor):
        if kind not in ('false positive','missed error') or scope not in ('instance','client','profile','company','conditional') or not all(s.strip() for s in (field,note,actor)) or len(note)>8000: raise ValueError('Complete feedback required')
        with closing(self.ledger.connect()) as c,c:
            c.execute('INSERT INTO agent_feedback(created,audit_id,field,kind,scope,note,actor) VALUES(?,?,?,?,?,?,?)',(now(),audit_id,field,kind,scope,note,actor))
    def proposals(self):
        with closing(self.ledger.connect()) as c: return [dict(r) for r in c.execute('SELECT * FROM agent_feedback ORDER BY id DESC LIMIT 100')]

"""Local prototype sign-in and account administration; not an OS security boundary."""
import hashlib
import hmac
import secrets
import re
import time
from contextlib import closing
from dataclasses import dataclass

@dataclass(frozen=True)
class Identity:
    username: str
    name: str
    role: str

class Accounts:
    def __init__(self, ledger):
        self.ledger=ledger
        with closing(ledger.connect()) as c,c:
            c.executescript('''CREATE TABLE IF NOT EXISTS local_users(username TEXT PRIMARY KEY, name TEXT NOT NULL, role TEXT NOT NULL, salt BLOB NOT NULL, digest BLOB NOT NULL, active INTEGER NOT NULL DEFAULT 1, failures INTEGER NOT NULL DEFAULT 0, locked_until REAL NOT NULL DEFAULT 0);''')
    @staticmethod
    def key(password,salt):
        return hashlib.scrypt(password.encode('utf-8'),salt=salt,n=16384,r=8,p=2,dklen=32)
    def empty(self):
        with closing(self.ledger.connect()) as c: return c.execute('SELECT COUNT(*) FROM local_users').fetchone()[0]==0
    def _insert(self,c,username,name,password,role):
        username=username.strip().lower(); name=name.strip()
        if not re.fullmatch(r'[a-z0-9][a-z0-9_.-]{2,63}',username) or not name or len(name)>120: raise ValueError('Enter a name and a 3–64 character username.')
        if role not in ('Administrator','Operator'): raise ValueError('Invalid role.')
        if not 12<=len(password)<=256: raise ValueError('Password must be 12–256 characters.')
        salt=secrets.token_bytes(16)
        if c.execute('SELECT 1 FROM local_users WHERE username=?',(username,)).fetchone(): raise ValueError('Username already exists.')
        c.execute('INSERT INTO local_users(username,name,role,salt,digest) VALUES(?,?,?,?,?)',(username,name,role,salt,self.key(password,salt)))
        return Identity(username,name,role)
    def bootstrap(self,username,name,password):
        with closing(self.ledger.connect()) as c,c:
            c.execute('BEGIN IMMEDIATE')
            if c.execute('SELECT 1 FROM local_users LIMIT 1').fetchone(): raise ValueError('Administrator already configured.')
            return self._insert(c,username,name,password,'Administrator')
    def authenticate(self,username,password):
        if len(username)>64 or len(password)>256: return None
        with closing(self.ledger.connect()) as c,c:
            c.execute('BEGIN IMMEDIATE'); row=c.execute('SELECT * FROM local_users WHERE username=?',(username.strip().lower(),)).fetchone()
            salt=row['salt'] if row else b'\x00'*16
            digest=self.key(password,salt)
            if not row or not row['active'] or row['locked_until']>time.time(): return None
            if not hmac.compare_digest(digest,row['digest']):
                n=row['failures']+1; c.execute('UPDATE local_users SET failures=?,locked_until=? WHERE username=?',(0 if n>=5 else n,time.time()+30 if n>=5 else 0,row['username'])); return None
            c.execute('UPDATE local_users SET failures=0,locked_until=0 WHERE username=?',(row['username'],))
            return Identity(row['username'],row['name'],row['role'])
    def _admin(self,c,actor,password):
        row=c.execute('SELECT * FROM local_users WHERE username=?',(actor.username,)).fetchone() if isinstance(actor,Identity) else None
        if not row or not row['active'] or row['role']!='Administrator' or len(password)>256 or not hmac.compare_digest(self.key(password,row['salt']),row['digest']): raise ValueError('Administrator credentials required.')
    def create(self,actor,admin_password,username,name,password,role='Operator'):
        with closing(self.ledger.connect()) as c,c:
            c.execute('BEGIN IMMEDIATE'); self._admin(c,actor,admin_password); return self._insert(c,username,name,password,role)
    def users(self,actor,admin_password):
        with closing(self.ledger.connect()) as c:
            self._admin(c,actor,admin_password); return [dict(r) for r in c.execute('SELECT username,name,role,active FROM local_users ORDER BY username')]
    def set_active(self,actor,admin_password,username,active):
        with closing(self.ledger.connect()) as c,c:
            c.execute('BEGIN IMMEDIATE'); self._admin(c,actor,admin_password)
            if username==actor.username: raise ValueError('Cannot deactivate your own account.')
            if c.execute('UPDATE local_users SET active=? WHERE username=?',(int(bool(active)),username)).rowcount!=1: raise ValueError('Unknown account.')
    def reset(self,actor,admin_password,username,password):
        if not 12<=len(password)<=256: raise ValueError('Password must be 12–256 characters.')
        with closing(self.ledger.connect()) as c,c:
            c.execute('BEGIN IMMEDIATE'); self._admin(c,actor,admin_password); salt=secrets.token_bytes(16)
            if c.execute('UPDATE local_users SET salt=?,digest=?,failures=0,locked_until=0 WHERE username=?',(salt,self.key(password,salt),username)).rowcount!=1: raise ValueError('Unknown account.')

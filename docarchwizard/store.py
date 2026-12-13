"""Local audit ledger and content-addressed evidence. No automatic file deletion."""
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import tempfile
from datetime import datetime, timezone
from contextlib import closing

MAX_FILE = 32 * 1024 * 1024
SCHEMA = '''
CREATE TABLE IF NOT EXISTS audits (
 id INTEGER PRIMARY KEY, created TEXT NOT NULL, digest TEXT NOT NULL,
 source_name TEXT NOT NULL, payload TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS reviews (
 id INTEGER PRIMARY KEY, audit_id INTEGER NOT NULL REFERENCES audits(id),
 created TEXT NOT NULL, reviewer TEXT NOT NULL, note TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS review_audit ON reviews(audit_id);
'''

def now():
    return datetime.now(timezone.utc).isoformat()

class Ledger:
    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.evidence = self.root / 'evidence'
        self.evidence.mkdir(exist_ok=True)
        self.db = self.root / 'audits.sqlite3'
        with closing(self.connect()) as conn, conn:
            conn.executescript(SCHEMA)

    def connect(self):
        c = sqlite3.connect(self.db, timeout=5)
        c.row_factory = sqlite3.Row
        c.execute('PRAGMA foreign_keys=ON')
        return c

    def preserve(self, path):
        path = Path(path)
        if not path.is_file():
            raise ValueError('Choose a readable regular file.')
        if path.suffix.lower() not in ('.png', '.jpg', '.jpeg', '.pdf', '.txt'):
            raise ValueError('Unsupported evidence extension.')
        h = hashlib.sha256()
        size = 0
        tmp = None
        try:
            with path.open('rb') as src, tempfile.NamedTemporaryFile(dir=self.evidence, delete=False) as dest:
                tmp = Path(dest.name)
                while chunk := src.read(1024 * 1024):
                    size += len(chunk)
                    if size > MAX_FILE:
                        raise ValueError('Evidence exceeds 32 MiB prototype limit.')
                    h.update(chunk)
                    dest.write(chunk)
                if not size:
                    raise ValueError('Empty evidence file.')
                dest.flush()
                os.fsync(dest.fileno())
            digest = h.hexdigest()
            target = self.evidence / digest
            if target.exists():
                if not self.verify(digest):
                    raise ValueError('Existing evidence failed integrity check.')
            else:
                os.replace(tmp, target)
            return digest
        finally:
            if tmp is not None:
                tmp.unlink(missing_ok=True)

    def verify(self, digest):
        if len(digest) != 64 or any(c not in '0123456789abcdef' for c in digest):
            return False
        try:
            h = hashlib.sha256()
            with (self.evidence / digest).open('rb') as f:
                while chunk := f.read(1024 * 1024):
                    h.update(chunk)
            return h.hexdigest() == digest
        except OSError:
            return False

    def save(self, digest, source_name, audit, provenance=None):
        if not self.verify(digest):
            raise ValueError('Cannot record audit without verified evidence.')
        payload = audit.to_dict()
        payload['provenance'] = provenance or {}
        with closing(self.connect()) as c, c:
            cur = c.execute('INSERT INTO audits(created,digest,source_name,payload) VALUES(?,?,?,?)',
                            (now(), digest, Path(source_name).name, json.dumps(payload)))
            return cur.lastrowid

    def review(self, audit_id, reviewer, note):
        if not reviewer.strip() or not note.strip():
            raise ValueError('Reviewer and review note are required.')
        with closing(self.connect()) as c, c:
            c.execute('INSERT INTO reviews(audit_id,created,reviewer,note) VALUES(?,?,?,?)',
                      (audit_id, now(), reviewer.strip(), note.strip()))

    def recent(self, limit=200):
        with closing(self.connect()) as c:
            return [dict(r) for r in c.execute('SELECT * FROM audits ORDER BY id DESC LIMIT ?', (min(max(limit,1),200),))]

    def get(self, audit_id):
        with closing(self.connect()) as c:
            row = c.execute('SELECT * FROM audits WHERE id=?', (audit_id,)).fetchone()
            if row is None:
                raise ValueError('Audit not found.')
            result = dict(row)
            result['reviews'] = [dict(r) for r in c.execute('SELECT * FROM reviews WHERE audit_id=? ORDER BY id', (audit_id,))]
            return result

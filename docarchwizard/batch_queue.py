"""Explicitly enabled development queue; no production writes or file moves."""
from pathlib import Path
from contextlib import closing

class BatchQueue:
    def __init__(self,ledger):
        self.ledger=ledger
        with closing(ledger.connect()) as c,c:
            c.execute('CREATE TABLE IF NOT EXISTS dev_batch_queue(path TEXT PRIMARY KEY,state TEXT NOT NULL)')
    def next(self,root):
        root=Path(root).resolve()
        if not root.is_dir(): raise ValueError('Queue directory unavailable')
        with closing(self.ledger.connect()) as c,c:
            c.execute('BEGIN IMMEDIATE')
            for p in sorted(root.iterdir()):
                if p.is_symlink() or not p.is_dir() or not p.name.startswith('synthetic-') or not (p/'manifest.json').is_file(): continue
                key=str(p.resolve())
                if c.execute('INSERT OR IGNORE INTO dev_batch_queue VALUES(?,?)',(key,'running')).rowcount: return key
        return None
    def finish(self,path,success):
        with closing(self.ledger.connect()) as c,c:
            if not c.execute('UPDATE dev_batch_queue SET state=? WHERE path=? AND state=?',('completed' if success else 'review',path,'running')).rowcount: raise ValueError('No running queue item')

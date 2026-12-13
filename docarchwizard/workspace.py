"""Isolate disposable source launches from persistent packaged installations."""
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
import os
import sys
import tempfile


@dataclass(frozen=True)
class Workspace:
    data: Path
    runtime: Path
    development: bool

    @property
    def preferences(self):
        return self.data / 'preferences.ini'


@contextmanager
def launch_workspace(base=None, frozen=None):
    if base is None:
        base = Path(os.environ.get('LOCALAPPDATA') or Path.home()/'.local/share')/'D-ArchWizard'/'DocArchWizard'
    base = Path(base)
    packaged = bool(getattr(sys, 'frozen', False)) if frozen is None else bool(frozen)
    if packaged:
        data = base/'distribution'
        data.mkdir(parents=True, exist_ok=True)
        yield Workspace(data, data, False)
    else:
        parent = base/'development-sessions'
        parent.mkdir(parents=True, exist_ok=True)
        # Reuse only the verified model/runtime files from the old prototype.
        # Never open, migrate, or delete its database or company memory.
        with tempfile.TemporaryDirectory(prefix='session-', dir=parent) as folder:
            yield Workspace(Path(folder), base/'prototype', True)

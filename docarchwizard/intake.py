"""Synthetic intake orchestration. No scanner access or real AI inference."""
from dataclasses import dataclass
from pathlib import Path
import tempfile
from .fixtures import fixture_text, run_case

DEMO_BATCH = ('Clean comparison', 'Wrong sample', 'Clean comparison', 'Illegible sample', 'Clean comparison')

@dataclass(frozen=True)
class IntakeResult:
    name: str
    audit_id: int
    registered: bool
    explanation: str


def process_demo(ledger, case, sequence):
    """Register only verified, persisted clean synthetic comparisons; never approve."""
    name = f'demo-{sequence:02d}-{case.lower().replace(" ", "-")}.txt'
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / name
        path.write_text(fixture_text(case), encoding='utf-8')
        digest = ledger.preserve(path)
    audit = run_case(case)
    aid = ledger.save(digest, name, audit, {'reference': 'synthetic mock orders', 'extraction': 'synthetic fixture, not AI', 'intake': 'demo', 'route': 'registered' if audit.clean else 'needs review'})
    return IntakeResult(name, aid, audit.clean, 'Verified synthetic comparison; not approval.' if audit.clean else '; '.join(f.explanation for f in audit.findings if f.state.value != 'match'))

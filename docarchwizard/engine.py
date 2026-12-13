"""Pure, deterministic audit logic; no Qt, network or AI dependencies."""
from dataclasses import dataclass, asdict
from datetime import date, datetime
from enum import Enum
import re

RULE_VERSION = 'synthetic-1'
FIELDS = ('sample_id', 'collection_date')

class State(str, Enum):
    MATCH = 'match'
    MISMATCH = 'mismatch'
    MISSING = 'missing'
    UNCERTAIN = 'uncertain'
    INVALID = 'invalid'
    BLOCKED = 'blocked'

@dataclass(frozen=True)
class Evidence:
    value: str = ''
    uncertain: bool = False
    origin: str = 'manual transcription'
    page: int = 1

@dataclass(frozen=True)
class Finding:
    field: str
    observed: str
    reference: str
    state: State
    explanation: str
    origin: str = ''
    page: int = 1

@dataclass(frozen=True)
class Audit:
    order_id: str
    findings: tuple[Finding, ...]
    rule_version: str = RULE_VERSION

    @property
    def clean(self):
        return bool(self.findings) and all(f.state == State.MATCH for f in self.findings)

    def to_dict(self):
        return dict(order_id=self.order_id, rule_version=self.rule_version,
                    clean=self.clean, findings=[asdict(f) for f in self.findings])

class MockOrders:
    """Read-only synthetic adapter; not a vendor integration."""
    def __init__(self, records):
        self._records = {key: dict(value) for key, value in records.items()}

    def lookup(self, order_id):
        value = self._records.get(order_id)
        return dict(value) if value is not None else None


def compare(labels, independently_selected, observed, orders, *, label_uncertain=False):
    """Reject ambiguous identity before reading references. Never fuzzy-match IDs."""
    labels = tuple(labels)
    reason = None
    if label_uncertain or len(labels) != 1 or not labels[0] or not labels[0].strip():
        reason = 'Exactly one readable label is required.'
    elif independently_selected and labels[0] != independently_selected:
        reason = 'Label disagrees with independently selected work order.'
    else:
        reference = orders.lookup(labels[0])
        if reference is None:
            reason = 'No exact work order exists in the synthetic reference.'
    if reason:
        return Audit('', (Finding('work_order', repr(labels), independently_selected or '', State.BLOCKED, reason),))
    findings = []
    for field in FIELDS:
        ev = observed.get(field, Evidence())
        ref = reference.get(field, '')
        state, explanation = classify(field, ev, ref)
        findings.append(Finding(field, ev.value, ref, state, explanation, ev.origin, ev.page))
    return Audit(labels[0], tuple(findings))


def valid_date(value):
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
        return False
    try:
        date.fromisoformat(value)
        return True
    except ValueError:
        return False


def classify(field, ev, ref):
    if ev.uncertain:
        return State.UNCERTAIN, 'Transcription is uncertain; inspect original.'
    if not ev.value.strip() or not ref.strip():
        return State.MISSING, 'Required source or reference value is missing.'
    if field == 'collection_date' and not (valid_date(ev.value) and valid_date(ref)):
        return State.INVALID, 'Expected an actual calendar date in YYYY-MM-DD format.'
    if ev.value != ref:
        return State.MISMATCH, 'Source and reference differ; identifiers are preserved exactly.'
    return State.MATCH, 'Exact match under the synthetic rule set.'

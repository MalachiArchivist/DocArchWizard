"""Future integration contracts. No network or inference implementation enabled."""
from typing import Protocol
from dataclasses import dataclass

@dataclass(frozen=True)
class ExtractionProposal:
    field: str
    text: str
    confidence: float | None
    page: int
    provider: str
    model_version: str
    # A proposal is never an approval or an authoritative transcription.

class ExtractionProvider(Protocol):
    def propose(self, evidence_path, field: str) -> ExtractionProposal: ...

class OrderProvider(Protocol):
    def lookup(self, order_id: str) -> dict[str, str] | None: ...

class BarcodeProvider(Protocol):
    def decode(self, evidence_path) -> tuple[str, ...]: ...

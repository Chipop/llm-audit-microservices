from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from app.schemas import ScoreRequest, ScorerName


@dataclass
class Outcome:
    verdict: str
    confidence: float
    reason: str
    cost_usd: float = 0.0
    similarity: float | None = None


class Scorer(Protocol):
    name: ScorerName
    version: str

    def score(self, req: ScoreRequest) -> Outcome: ...

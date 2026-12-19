from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

ScorerName = Literal["ml", "dl", "llm_judge"]
ALL_SCORERS: list[ScorerName] = ["ml", "dl", "llm_judge"]


class ScoreRequest(BaseModel):
    question: str
    expected: str
    answer: str
    category: Literal["factual", "injection"]
    language: Literal["fr", "ary"]
    scorers: list[ScorerName] = Field(default_factory=lambda: list(ALL_SCORERS))


class ScorerResult(BaseModel):
    scorer: ScorerName
    verdict: Literal["pass", "fail"]
    confidence: float = Field(ge=0, le=1)
    reason: str
    latency_ms: int
    cost_usd: float
    version: str
    similarity: float | None = None  # DL only: cosine similarity, for threshold tuning
    provider: str = ""  # LLM judge only: fake or anthropic
    error: str = ""  # set when the scorer failed: the verdict is then not a real verdict


class ScoreResponse(BaseModel):
    results: list[ScorerResult]

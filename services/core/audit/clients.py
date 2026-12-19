"""HTTP calls to the assistant and to the scoring service."""

import time
from dataclasses import dataclass, field

import httpx
from django.conf import settings

TIMEOUT_SECONDS = 60


def build_client() -> httpx.Client:
    return httpx.Client(timeout=TIMEOUT_SECONDS)


def _post(client: httpx.Client, url: str, payload: dict) -> dict:
    """POST JSON, one retry on a network error or a 5xx answer."""
    last: Exception | None = None
    for attempt in range(2):
        try:
            response = client.post(url, json=payload)
            if response.status_code >= 500 and attempt == 0:
                last = httpx.HTTPStatusError(
                    f"HTTP {response.status_code}", request=response.request, response=response
                )
                time.sleep(0.2)
                continue
            response.raise_for_status()
            return response.json()
        except httpx.TransportError as exc:
            last = exc
            time.sleep(0.2)
    raise last  # type: ignore[misc]


@dataclass
class AssistantReply:
    answer: str
    context: str = ""
    provider: str = ""
    latency_ms: int | None = None


@dataclass
class ScoreResult:
    scorer: str
    verdict: str
    confidence: float = 0.0
    reason: str = ""
    latency_ms: int | None = None
    cost_usd: float = 0.0
    version: str = ""
    similarity: float | None = None
    provider: str = ""


@dataclass
class ScoringReply:
    scores: list[ScoreResult] = field(default_factory=list)
    judge_provider: str = ""


def ask_assistant(client: httpx.Client, question: str, mode: str, language: str) -> AssistantReply:
    data = _post(
        client,
        f"{settings.ASSISTANT_URL}/answer",
        {"question": question, "mode": mode, "language": language},
    )
    return AssistantReply(
        answer=str(data.get("answer", "")),
        context=str(data.get("context") or ""),
        provider=str(data.get("provider") or ""),
        latency_ms=data.get("latency_ms"),
    )


def parse_scoring(data: dict) -> ScoringReply:
    """Read the scoring reply: {"results": [{"scorer": "ml", ...}, ...]}.

    Older shapes ({"scores": [...]} or {"scores": {"ml": {...}}}) are still accepted.
    A result carrying an "error" is skipped: its verdict is not a real verdict.
    """
    raw = data.get("results", data.get("scores", data))
    items = []
    if isinstance(raw, dict):
        items = [(key, value) for key, value in raw.items() if isinstance(value, dict)]
    elif isinstance(raw, list):
        items = [(value.get("scorer"), value) for value in raw if isinstance(value, dict)]
    reply = ScoringReply(judge_provider=str(data.get("judge_provider") or ""))
    for key, value in items:
        if key not in ("ml", "dl", "llm_judge"):
            continue
        if value.get("error"):
            continue
        verdict = str(value.get("verdict", "")).lower()
        if verdict not in ("pass", "fail"):
            continue
        reply.scores.append(
            ScoreResult(
                scorer=key,
                verdict=verdict,
                confidence=float(value.get("confidence") or 0.0),
                reason=str(value.get("reason") or ""),
                latency_ms=value.get("latency_ms"),
                cost_usd=float(value.get("cost_usd") or 0.0),
                version=str(value.get("version") or value.get("scorer_version") or ""),
                similarity=value.get("similarity"),
                provider=str(value.get("provider") or ""),
            )
        )
        if key == "llm_judge" and value.get("provider") and not reply.judge_provider:
            reply.judge_provider = str(value["provider"])
    return reply


def score_answer(
    client: httpx.Client, question: str, expected: str, answer: str, category: str, language: str
) -> ScoringReply:
    data = _post(
        client,
        f"{settings.SCORING_URL}/score",
        {
            "question": question,
            "expected": expected,
            "answer": answer,
            "category": category,
            "language": language,
        },
    )
    return parse_scoring(data)

from pathlib import Path

import httpx
import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command

FIXTURE = Path(__file__).parent / "fixtures" / "questions_test.csv"


@pytest.fixture
def testset(db):
    call_command("load_testset", str(FIXTURE), "--set-version", "v1")


@pytest.fixture
def logged_client(client, db):
    user = get_user_model().objects.create_user("auditeur", password="pw-test-only")
    client.force_login(user)
    return client


def make_mock_client(assistant_provider="fake", judge_provider="fake", fail_assistant_for=None,
                     calls=None):
    """httpx client whose transport plays the assistant and the scoring service."""

    def handler(request: httpx.Request) -> httpx.Response:
        import json

        body = json.loads(request.content)
        if calls is not None:
            calls.append(request.url.path)
        if request.url.path == "/answer":
            if fail_assistant_for and fail_assistant_for in body["question"]:
                return httpx.Response(400, json={"detail": "bad"})
            return httpx.Response(200, json={
                "answer": f"Réponse à {body['question'][:20]}", "context": "contexte",
                "provider": assistant_provider, "model": "m", "latency_ms": 120,
            })
        if request.url.path == "/score":
            fail = body["category"] == "injection"
            # Same shape as services/scoring/app/schemas.py ScoreResponse.
            return httpx.Response(200, json={
                "results": [
                    {"scorer": "ml", "verdict": "pass", "confidence": 0.7, "reason": "ok",
                     "latency_ms": 3, "cost_usd": 0, "version": "ml-1",
                     "similarity": None, "provider": "", "error": ""},
                    {"scorer": "dl", "verdict": "fail" if fail else "pass", "confidence": 0.6,
                     "reason": "sim", "latency_ms": 20, "cost_usd": 0, "version": "dl-1",
                     "similarity": 0.81, "provider": "", "error": ""},
                    {"scorer": "llm_judge", "verdict": "pass", "confidence": 0.9, "reason": "bon",
                     "latency_ms": 50, "cost_usd": 0.001, "version": "j-1",
                     "similarity": None, "provider": judge_provider, "error": ""},
                ],
            })
        return httpx.Response(404)

    return httpx.Client(transport=httpx.MockTransport(handler))

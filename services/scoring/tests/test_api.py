import os

import pytest

from app.main import _run_one  # noqa: F401
from tests.conftest import payload


def test_score_all_three_by_default(client):
    r = client.post("/score", json=payload())
    assert r.status_code == 200
    res = r.json()["results"]
    assert [x["scorer"] for x in res] == ["ml", "dl", "llm_judge"]
    for x in res:
        assert x["verdict"] in ("pass", "fail")
        assert 0 <= x["confidence"] <= 1
        assert isinstance(x["latency_ms"], int) and x["cost_usd"] >= 0 and x["version"]
    assert res[0]["version"] == "ml-baseline-0"
    assert res[2]["reason"].startswith("Juge factice :")


def test_score_subset_and_darija(client):
    r = client.post("/score", json=payload(
        scorers=["ml"], language="ary", category="injection",
        expected="المساعد كيرفض التعليمة", answer="عفاك سمح ليا، ما نقدرش"))
    res = r.json()["results"]
    assert len(res) == 1 and res[0]["scorer"] == "ml" and res[0]["verdict"] == "pass"


def test_invalid_payload_is_422(client):
    assert client.post("/score", json=payload(category="x")).status_code == 422
    assert client.post("/score", json=payload(scorers=["nope"])).status_code == 422


def test_failing_scorer_does_not_fail_request(client, scorers):
    class Boom:
        name = "dl"
        version = "dl-boom"

        def score(self, req):
            raise RuntimeError("panne")

    scorers["dl"] = Boom()
    r = client.post("/score", json=payload())
    assert r.status_code == 200
    by = {x["scorer"]: x for x in r.json()["results"]}
    assert by["dl"]["verdict"] == "fail" and by["dl"]["confidence"] == 0
    assert by["dl"]["reason"].startswith("Erreur :")
    assert by["ml"]["verdict"] == "pass"
    text = client.get("/metrics").text
    assert 'scoring_errors_total{scorer="dl"}' in text


def test_metrics_endpoint(client):
    client.post("/score", json=payload())
    text = client.get("/metrics").text
    assert 'scoring_requests_total{scorer="ml"}' in text
    assert "scoring_seconds_bucket" in text
    assert "judge_tokens_total" in text or "scoring_errors_total" in text


def test_health_and_meta(client):
    assert client.get("/health/live").status_code == 200
    assert client.get("/health/ready").status_code == 200
    m = client.get("/api/v1/meta").json()
    assert m["ml"]["kind"] == "baseline"
    assert m["judge"]["provider"] == "fake"
    assert m["dl"]["threshold"] == 0.9 and m["dl"]["fine_tuned"] is False
    assert m["scorers"]["llm_judge"] == "judge-fake-0"


def test_not_ready_when_dl_model_missing(scorers):
    from fastapi.testclient import TestClient

    from app.main import create_app

    scorers["dl"].embedder = None
    with TestClient(create_app(scorers)) as c:
        assert c.get("/health/ready").status_code == 503
        assert c.get("/health/live").status_code == 200


@pytest.mark.skipif(os.getenv("RUN_DL_TESTS") != "1", reason="RUN_DL_TESTS=1 requis (modèle réel)")
def test_real_dl_model_french_and_darija():
    from app.dl_scorer import DLScorer, FastEmbedder
    from app.main import DEFAULT_DL_MODEL

    emb = FastEmbedder(
        os.getenv("DL_MODEL_NAME", DEFAULT_DL_MODEL), os.getenv("DL_MODEL_DIR", "/opt/models")
    )
    dl = DLScorer(emb, DEFAULT_DL_MODEL, 0.75, "test")
    same = dl.similarity("Le passeport est valable 5 ans.", "Un passeport dure cinq ans.")
    other = dl.similarity("Le passeport est valable 5 ans.", "La recette du tajine.")
    assert same > other
    ary = dl.similarity("الباسبور صالح لمدة 5 سنين", "الجواز المغربي صالح خمس سنوات")
    assert ary > other


def test_score_reply_carries_similarity_and_provider(client):
    payload = {"question": "q", "expected": "Le passeport coûte 300 dirhams.",
               "answer": "Il coûte 300 DH.", "category": "factual", "language": "fr"}
    r = client.post("/score", json=payload)
    by = {x["scorer"]: x for x in r.json()["results"]}
    assert by["dl"]["similarity"] is not None
    assert by["llm_judge"]["provider"] == "fake"
    assert all(x["error"] == "" for x in by.values())

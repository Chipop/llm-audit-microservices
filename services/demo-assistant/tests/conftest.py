from pathlib import Path

import pytest
from fastapi.testclient import TestClient

FIXTURES = Path(__file__).parent / "fixtures" / "corpus"


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setenv("CORPUS_DIR", str(FIXTURES))
    monkeypatch.setenv("LLM_PROVIDER", "fake")
    monkeypatch.setenv("RETRIEVAL_MODE", "bm25")  # tests stay offline: no model download
    from app.main import app

    with TestClient(app) as c:
        yield c


@pytest.fixture()
def empty_client(monkeypatch, tmp_path):
    monkeypatch.setenv("CORPUS_DIR", str(tmp_path))
    monkeypatch.setenv("LLM_PROVIDER", "fake")
    monkeypatch.setenv("RETRIEVAL_MODE", "bm25")  # tests stay offline: no model download
    from app.main import app

    with TestClient(app) as c:
        yield c

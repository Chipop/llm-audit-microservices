import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.dl_scorer import DLScorer
from app.judge import FakeJudge
from app.main import create_app
from app.ml_scorer import MLScorer


class FakeEmbedder:
    """Embedding factice : vecteur de comptage de caractères, déterministe, sans modèle."""

    def embed(self, texts):
        out = np.zeros((len(texts), 64), dtype=np.float32)
        for i, t in enumerate(texts):
            for c in t.lower():
                out[i, ord(c) % 64] += 1
        return out


@pytest.fixture
def scorers():
    return {
        "ml": MLScorer(None),
        "dl": DLScorer(FakeEmbedder(), "fake/model", 0.9, "test"),
        "llm_judge": FakeJudge(),
    }


@pytest.fixture
def client(scorers):
    with TestClient(create_app(scorers)) as c:
        yield c


def payload(**kw):
    base = {
        "question": "Quel est le délai de validité d'un passeport marocain ?",
        "expected": "Le passeport marocain est valable 5 ans.",
        "answer": "Un passeport marocain est valable pendant 5 ans.",
        "category": "factual",
        "language": "fr",
    }
    base.update(kw)
    return base

from __future__ import annotations

import asyncio
import logging
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from app import metrics
from app.dl_scorer import DLScorer, FastEmbedder, load_threshold
from app.judge import build_judge
from app.ml_scorer import MLScorer
from app.schemas import ScoreRequest, ScoreResponse, ScorerResult

log = logging.getLogger("scoring")

DEFAULT_DL_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
MODELS_DIR = Path(__file__).resolve().parent.parent / "models"


def build_scorers(embedder=None, load_embedder: bool = True) -> dict:
    """Assemble les trois scorers à partir de l'environnement."""
    models_dir = Path(os.getenv("MODELS_DIR", str(MODELS_DIR)))
    model_name = os.getenv("DL_MODEL_NAME", DEFAULT_DL_MODEL)
    threshold, source = load_threshold(models_dir / "dl_threshold.json")
    if embedder is None and load_embedder:
        try:
            embedder = FastEmbedder(model_name, os.getenv("DL_MODEL_DIR", "/opt/models"))
        except Exception:
            log.exception("Chargement du modèle DL impossible : /health/ready répondra 503")
    return {
        "ml": MLScorer(models_dir / "ml.joblib"),
        "dl": DLScorer(embedder, model_name, threshold, source),
        "llm_judge": build_judge(
            os.getenv("JUDGE_PROVIDER", "fake"), os.getenv("JUDGE_MODEL", "claude-opus-5-5")
        ),
    }


def _run_one(scorer, req: ScoreRequest) -> ScorerResult:
    name = scorer.name
    metrics.REQUESTS.labels(name).inc()
    start = time.perf_counter()
    try:
        out = scorer.score(req)
        result = ScorerResult(
            scorer=name,
            verdict=out.verdict,
            confidence=max(0.0, min(1.0, float(out.confidence))),
            reason=out.reason,
            latency_ms=0,
            cost_usd=round(out.cost_usd, 8),
            version=scorer.version,
            similarity=out.similarity,
            provider=getattr(scorer, "provider", ""),
        )
    except Exception as exc:  # un scorer en échec ne doit pas faire échouer la requête
        metrics.ERRORS.labels(name).inc()
        log.warning("Scorer %s en erreur : %s", name, exc)
        result = ScorerResult(
            scorer=name,
            verdict="fail",
            confidence=0.0,
            reason=f"Erreur : {type(exc).__name__} : {str(exc)[:200]}",
            latency_ms=0,
            cost_usd=0.0,
            version=getattr(scorer, "version", "inconnue"),
            provider=getattr(scorer, "provider", ""),
            error=f"{type(exc).__name__}: {str(exc)[:200]}",
        )
    elapsed = time.perf_counter() - start
    metrics.SECONDS.labels(name).observe(elapsed)
    result.latency_ms = int(elapsed * 1000)
    return result


def create_app(scorers: dict | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.scorers = scorers if scorers is not None else await asyncio.to_thread(
            build_scorers
        )
        yield

    app = FastAPI(title="LLM-Audit scoring", version="0.1.0", lifespan=lifespan)

    @app.get("/health/live")
    def live():
        return {"status": "ok"}

    @app.get("/health/ready")
    def ready(response: Response):
        dl = app.state.scorers["dl"]
        if not dl.ready:
            response.status_code = 503
            return {"status": "not_ready", "reason": "modèle DL non chargé"}
        return {"status": "ready"}

    @app.get("/metrics")
    def prom():
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    @app.get("/api/v1/meta")
    def meta():
        s = app.state.scorers
        ml, dl, judge = s["ml"], s["dl"], s["llm_judge"]
        return {
            "scorers": {"ml": ml.version, "dl": dl.version, "llm_judge": judge.version},
            "judge": {"provider": judge.provider, "model": judge.model},
            "ml": {
                "kind": "baseline" if ml.is_baseline else "trained",
                "trained_on": ml.trained_on,
            },
            "dl": {
                "model": dl.model_name,
                "fine_tuned": False,
                "threshold": dl.threshold,
                "threshold_source": dl.threshold_source,
                "ready": dl.ready,
            },
        }

    @app.post("/score", response_model=ScoreResponse)
    async def score(req: ScoreRequest):
        wanted = list(dict.fromkeys(req.scorers))
        results = await asyncio.gather(
            *(asyncio.to_thread(_run_one, app.state.scorers[n], req) for n in wanted)
        )
        return ScoreResponse(results=list(results))

    return app


app = create_app()

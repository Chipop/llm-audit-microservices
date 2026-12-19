"""Outils communs aux scripts ml/ : chargement du CSV et variables identiques au service."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

SERVICE_DIR = Path(__file__).resolve().parent.parent / "services" / "scoring"
sys.path.insert(0, str(SERVICE_DIR))

from app.features import FEATURE_NAMES, compute_features, to_vector  # noqa: E402

__all__ = [
    "FEATURE_NAMES", "SERVICE_DIR", "check_groups", "feature_matrix", "load_labeled", "metrics",
]

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

REQUIRED = ["answer_id", "pair_id", "language", "category", "question", "expected", "answer",
            "human_verdict"]


def load_labeled(path: str) -> pd.DataFrame:
    """Lit l'export et ne garde que les lignes avec un verdict humain pass/fail."""
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise SystemExit(f"Colonnes manquantes dans {path} : {', '.join(missing)}")
    df["human_verdict"] = df["human_verdict"].str.strip().str.lower()
    df = df[df["human_verdict"].isin(["pass", "fail"])].reset_index(drop=True)
    if df.empty:
        raise SystemExit("Aucune ligne avec un verdict humain pass/fail.")
    df["y"] = (df["human_verdict"] == "pass").astype(int)
    return df


def feature_matrix(df: pd.DataFrame) -> np.ndarray:
    rows = [
        to_vector(compute_features(r.expected, r.answer, r.question, r.category, r.language))
        for r in df.itertuples()
    ]
    return np.asarray(rows, dtype=float)


def check_groups(df: pd.DataFrame, folds: int = 5) -> int:
    n = df["pair_id"].nunique()
    if n < 2:
        raise SystemExit("Il faut au moins 2 pair_id différents pour une validation par groupes.")
    k = min(folds, n)
    if k < folds:
        print(f"Attention : {n} paires, validation croisée en {k} plis (au lieu de {folds}).")
    if df["y"].nunique() < 2:
        raise SystemExit("Un seul type de verdict humain : entraînement impossible.")
    return k


def metrics(y_true, y_pred) -> dict[str, float]:
    from sklearn.metrics import (
        accuracy_score,
        cohen_kappa_score,
        f1_score,
        precision_score,
        recall_score,
    )

    return {
        "accuracy": accuracy_score(y_true, y_pred),
        "precision": precision_score(y_true, y_pred, zero_division=0),
        "recall": recall_score(y_true, y_pred, zero_division=0),
        "f1": f1_score(y_true, y_pred, zero_division=0),
        "kappa": cohen_kappa_score(y_true, y_pred) if len(set(y_true)) > 1 or len(set(y_pred)) > 1
        else float("nan"),
    }

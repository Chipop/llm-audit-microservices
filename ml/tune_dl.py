"""Règle le seuil du scorer DL sur les verdicts humains (modèle d'embedding inchangé)."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import f1_score
from sklearn.model_selection import GroupKFold

from common import check_groups, load_labeled, metrics


def similarities(df: pd.DataFrame) -> np.ndarray:
    """Utilise dl_similarity si l'export la contient, sinon calcule avec le vrai modèle."""
    if "dl_similarity" in df.columns and (df["dl_similarity"].str.strip() != "").all():
        return df["dl_similarity"].astype(float).to_numpy()
    from app.dl_scorer import FastEmbedder, cosine
    from app.main import DEFAULT_DL_MODEL

    emb = FastEmbedder(os.getenv("DL_MODEL_NAME", DEFAULT_DL_MODEL),
                       os.getenv("DL_MODEL_DIR", "/opt/models"))
    out = []
    for r in df.itertuples():
        v = emb.embed([r.answer, r.expected])
        out.append(cosine(v[0], v[1]))
    return np.asarray(out)


def best_threshold(sim: np.ndarray, y: np.ndarray) -> float:
    cands = np.unique(np.round(sim, 3))
    scores = [f1_score(y, (sim >= t).astype(int), zero_division=0) for t in cands]
    best = np.flatnonzero(np.isclose(scores, max(scores)))
    return float(np.median(cands[best]))  # milieu du plateau de F1 maximal


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--labels", required=True)
    ap.add_argument("--out", required=True, help="chemin de dl_threshold.json")
    args = ap.parse_args()

    df = load_labeled(args.labels)
    sim, y = similarities(df), df["y"].to_numpy()
    k = check_groups(df)

    thresholds, oof = [], np.zeros(len(df), dtype=int)
    for i, (tr, te) in enumerate(GroupKFold(n_splits=k).split(sim, y, groups=df["pair_id"]), 1):
        t = best_threshold(sim[tr], y[tr])
        thresholds.append(t)
        oof[te] = (sim[te] >= t).astype(int)
        s = metrics(y[te], oof[te])
        print(f"pli {i} : seuil {t:.3f}  F1 hors pli {s['f1']:.3f}  accuracy {s['accuracy']:.3f}")
    s = metrics(y, oof)
    print(f"Hors pli (tous les plis) : accuracy {s['accuracy']:.3f}  F1 {s['f1']:.3f}  "
          f"kappa {s['kappa']:.3f}")
    mean_t = float(np.mean(thresholds))
    print(f"Seuil moyen retenu : {mean_t:.3f} (écart-type {np.std(thresholds):.3f})")

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({
        "threshold": round(mean_t, 4),
        "tuned_on": f"{len(df)} lignes, {df['pair_id'].nunique()} paires (verdicts humains)",
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Seuil enregistré : {out}")


if __name__ == "__main__":
    main()

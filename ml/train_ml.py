"""Entraîne le scorer ML (régression logistique) sur les verdicts humains."""

from __future__ import annotations

import argparse
import datetime as dt
from pathlib import Path

import joblib
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold

from common import FEATURE_NAMES, check_groups, feature_matrix, load_labeled, metrics


def make_model() -> LogisticRegression:
    return LogisticRegression(class_weight="balanced", max_iter=1000)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--labels", required=True, help="CSV exporté par core")
    ap.add_argument("--out", required=True, help="chemin de ml.joblib")
    args = ap.parse_args()

    df = load_labeled(args.labels)
    X, y = feature_matrix(df), df["y"].to_numpy()
    k = check_groups(df)

    print(f"{len(df)} lignes, {df['pair_id'].nunique()} paires, {int(y.sum())} pass / "
          f"{int((1 - y).sum())} fail")
    rows = []
    for i, (tr, te) in enumerate(GroupKFold(n_splits=k).split(X, y, groups=df["pair_id"]), 1):
        if len(set(y[tr])) < 2:
            print(f"pli {i} : un seul type de verdict dans l'entraînement, pli ignoré")
            continue
        m = make_model().fit(X[tr], y[tr])
        s = metrics(y[te], m.predict(X[te]))
        rows.append(s)
        print(f"pli {i} : accuracy {s['accuracy']:.3f}  F1 {s['f1']:.3f}  kappa {s['kappa']:.3f}")
    if rows:
        for key in ("accuracy", "f1", "kappa"):
            print(f"moyenne {key} : {np.nanmean([r[key] for r in rows]):.3f}")

    model = make_model().fit(X, y)
    version = f"ml-lr-{dt.date.today():%Y%m%d}-n{len(df)}"
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(
        {
            "model": model,
            "feature_names": FEATURE_NAMES,
            "version": version,
            "trained_on": f"{len(df)} lignes, {df['pair_id'].nunique()} paires (verdicts humains)",
        },
        out,
    )
    print(f"Modèle enregistré : {out} ({version})")
    print("Rapportez les chiffres de validation croisée ci-dessus, pas ceux sur tout le jeu.")


if __name__ == "__main__":
    main()

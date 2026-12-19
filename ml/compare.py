"""Compare les trois scorers aux verdicts humains, avec intervalles de confiance bootstrap."""

from __future__ import annotations

import argparse

import numpy as np
import pandas as pd

from common import load_labeled, metrics

SCORERS = {"ML": "ml_verdict", "DL": "dl_verdict", "Juge LLM": "judge_verdict"}
KEYS = ["accuracy", "precision", "recall", "f1", "kappa"]


def bootstrap(df: pd.DataFrame, col: str, n: int = 1000, seed: int = 0):
    """Rééchantillonne les paires (pair_id) entières, pas les lignes."""
    rng = np.random.default_rng(seed)
    groups = {g: d.index.to_numpy() for g, d in df.groupby("pair_id")}
    ids = list(groups)
    y = df["y"].to_numpy()
    p = (df[col] == "pass").astype(int).to_numpy()
    draws = {k: [] for k in KEYS}
    for _ in range(n):
        idx = np.concatenate([groups[g] for g in rng.choice(ids, size=len(ids))])
        m = metrics(y[idx], p[idx])
        for k in KEYS:
            draws[k].append(m[k])
    return {k: (np.nanpercentile(v, 2.5), np.nanpercentile(v, 97.5)) if not np.all(np.isnan(v))
            else (float("nan"), float("nan")) for k, v in draws.items()}


def cell(point: float, ci: tuple[float, float]) -> str:
    return f"{point:.2f} [{ci[0]:.2f} ; {ci[1]:.2f}]"


def table(df: pd.DataFrame, title: str) -> str:
    lines = [f"### {title} (n = {len(df)}, paires = {df['pair_id'].nunique()})", "",
             "| Scorer | Accuracy | Précision | Rappel | F1 | Kappa |", "|---|---|---|---|---|---|"]
    for name, col in SCORERS.items():
        if col not in df.columns:
            lines.append(f"| {name} | colonne {col} absente | | | | |")
            continue
        sub = df[df[col].isin(["pass", "fail"])].reset_index(drop=True)
        if sub.empty or sub["pair_id"].nunique() < 2:
            lines.append(f"| {name} | trop peu de données | | | | |")
            continue
        m = metrics(sub["y"], (sub[col] == "pass").astype(int))
        ci = bootstrap(sub, col)
        lines.append(f"| {name} | " + " | ".join(cell(m[k], ci[k]) for k in KEYS) + " |")
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--labels", required=True)
    args = ap.parse_args()
    df = load_labeled(args.labels)
    for c in SCORERS.values():
        if c in df.columns:
            df[c] = df[c].str.strip().str.lower()

    print("# Comparaison des scorers avec les verdicts humains\n")
    print("Intervalles : bootstrap 95 %, 1000 tirages, rééchantillonnage par pair_id.\n")
    print(table(df, "Toutes langues"))
    for lang, label in (("fr", "Français"), ("ary", "Darija")):
        sub = df[df["language"] == lang].reset_index(drop=True)
        print()
        print(table(sub, label) if len(sub) else f"### {label}\n\nAucune ligne.")
    print("\nAttention : si le scorer ML a été entraîné sur ce même export, ses chiffres ici sont "
          "optimistes (mesurés sur les données d'entraînement). Pour le ML, rapportez la "
          "validation croisée par pair_id affichée par train_ml.py. Le seuil du DL souffre du "
          "même biais s'il a été réglé sur ces lignes.")
    print("Petit échantillon et un seul annotateur : les intervalles sont larges, le kappa mesure "
          "l'accord avec une seule personne.")


if __name__ == "__main__":
    main()

# Scripts ML

Ces scripts utilisent les verdicts humains pour entraîner le scorer ML, régler le seuil du scorer DL et comparer les trois scorers. Les variables du scorer ML sont importées du service (`services/scoring/app/features.py`), donc elles sont identiques.

## Entrée

Un CSV exporté par `core` avec les colonnes `answer_id,run_id,pair_id,language,category,question,expected,answer,human_verdict`. Les lignes sans verdict humain sont ignorées. Pour `compare.py`, ajoutez `ml_verdict,dl_verdict,judge_verdict`. La colonne `dl_similarity` est facultative pour `tune_dl.py`.

## Installation

```
py -3.12 -m venv .venv
.venv\Scripts\pip install -r ml/requirements.txt
```

`tune_dl.py` a aussi besoin de `fastembed` (voir `services/scoring/requirements.txt`) et du modèle dans `DL_MODEL_DIR`, sauf si le CSV contient `dl_similarity`.

## Ordre d'exécution

1. `python ml/train_ml.py --labels export.csv --out services/scoring/models/ml.joblib`
   Validation croisée en 5 plis, groupée par `pair_id`. Affiche accuracy, F1 et kappa par pli et en moyenne, puis entraîne sur toutes les lignes et enregistre le modèle.
2. `python ml/tune_dl.py --labels export.csv --out services/scoring/models/dl_threshold.json`
   Choisit dans chaque pli le seuil qui maximise le F1, affiche les scores hors pli, enregistre le seuil moyen. Le modèle d'embedding n'est pas modifié.
3. Reconstruire l'image du service, puis relancer un audit complet et exporter un nouveau CSV avec les trois verdicts.
4. `python ml/compare.py --labels export2.csv`
   Tableau Markdown : accuracy, précision, rappel, F1 et kappa de Cohen contre l'humain, avec intervalles bootstrap à 95 % (1000 tirages, par `pair_id`), pour toutes les langues puis pour fr et ary.

## Limites

- Petit échantillon : les intervalles sont larges et les plis contiennent peu de lignes.
- Un seul annotateur : le kappa mesure l'accord avec une personne, pas une vérité.
- Les chiffres du ML dans `compare.py` sont optimistes si le modèle a vu ces lignes. Rapportez la validation croisée de `train_ml.py`. Le seuil du DL a le même biais s'il a été réglé sur le même export.
- Pour un chiffre honnête, entraînez sur un export et comparez sur un autre export, jamais vu.
- La darija en écriture arabe est peu couverte par le modèle DL. Lisez les chiffres par langue.

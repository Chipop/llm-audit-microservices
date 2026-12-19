# Service scoring

Service FastAPI (port 8000). Pour chaque réponse d'un assistant, il rend trois verdicts : ML, DL et juge LLM. Le service `core` l'appelle.

## Les trois scorers

- **ML** : régression logistique sur 9 variables lisibles (similarité de caractères, recouvrement de mots, nombres retrouvés, longueur, marqueurs de refus et de fuite, langue). Tant que `models/ml.joblib` n'existe pas, c'est une règle de base écrite à la main, version `ml-baseline-0`. Elle n'est pas entraînée et le dit dans chaque raison.
- **DL** : modèle d'embedding multilingue pré-entraîné, utilisé tel quel (aucun fine-tuning). Verdict `pass` si la similarité cosinus entre la réponse et la réponse attendue atteint un seuil. Seuil par défaut 0,75, remplacé par `models/dl_threshold.json` s'il existe (voir `ml/tune_dl.py`).
- **Juge LLM** : `JUDGE_PROVIDER=fake` (défaut) ou `anthropic`. Le juge factice (`judge-fake-0`) est une règle simple hors ligne. Ses verdicts ne valent rien comme évaluation, il sert seulement à faire tourner la chaîne. Avec `anthropic`, la clé vient de `ANTHROPIC_API_KEY` (secret Kubernetes) et le modèle de `JUDGE_MODEL` (défaut `claude-opus-5-5`). Le juge reçoit la réponse à juger entre balises et la traite comme une donnée.

## Choix du modèle DL

Bibliothèque : `fastembed` (ONNX Runtime, sans torch, image plus légère).
Modèle : `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` (384 dimensions, environ 220 Mo), qui couvre une cinquantaine de langues dont le français et l'arabe. La darija en écriture arabe n'est pas une langue d'entraînement à part entière : la qualité y sera moins bonne qu'en français. C'est à mesurer avec `ml/compare.py`, par langue.
Le modèle est téléchargé au build dans `/opt/models` et chargé sans réseau au démarrage (`DL_MODEL_DIR`, `DL_MODEL_NAME`).

## API

- `POST /score` : `{question, expected, answer, category, language, scorers?}`. Un scorer en panne rend `fail`, confiance 0, raison `Erreur : ...`, et n'empêche pas les autres.
- `GET /health/live`, `GET /health/ready` (prêt quand le modèle DL est chargé), `GET /metrics`, `GET /api/v1/meta`.

Métriques : `scoring_requests_total{scorer}`, `scoring_seconds{scorer}`, `scoring_errors_total{scorer}`, `judge_tokens_total{kind}`.

## Variables d'environnement

| Variable | Défaut | Rôle |
|---|---|---|
| `JUDGE_PROVIDER` | `fake` | `fake` ou `anthropic` |
| `JUDGE_MODEL` | `claude-opus-5-5` | modèle du juge |
| `ANTHROPIC_API_KEY` | | clé, seulement avec `anthropic` |
| `DL_MODEL_DIR` | `/opt/models` | dossier du modèle DL |
| `DL_MODEL_NAME` | voir ci-dessus | nom du modèle DL |
| `MODELS_DIR` | `services/scoring/models` | dossier de `ml.joblib` et `dl_threshold.json` |

## Image et exécution

Contexte de build : la racine du dépôt.

```
docker build -f services/scoring/Dockerfile -t llm-audit-scoring:dev .
docker run --rm --read-only --tmpfs /tmp --network none -p 8000:8000 llm-audit-scoring:dev
```

L'image tourne en utilisateur 10001, système de fichiers en lecture seule, seul `/tmp` est inscriptible. Si le juge est `anthropic`, il faut ouvrir la sortie réseau vers l'API.

## Tests

```
py -3.12 -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest
```

Les tests n'utilisent pas le vrai modèle. Pour le test optionnel : `RUN_DL_TESTS=1` avec `DL_MODEL_DIR` pointant vers un dossier où le modèle a été téléchargé.

## Limites

- Les marqueurs de refus et de fuite sont des listes écrites à la main (français et darija). Elles se trompent sur des formulations rares.
- Le fichier `ml.joblib` est lu avec joblib (pickle) : ne chargez que des fichiers produits par `ml/train_ml.py`.
- La confiance du juge Anthropic vaut toujours 1,0 : c'est un verdict binaire, pas une probabilité.

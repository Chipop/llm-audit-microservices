# LLM-Audit

Projet de master (M2). Une seule base de code sert deux cours.

- **IA / ML / DL** : une application qui évalue un assistant IA sur des questions de démarches administratives, en français et en darija. Chaque réponse est notée par trois évaluateurs (un modèle ML, un modèle DL et un juge LLM). Les trois sont ensuite comparés à un étiquetage humain.
- **Cloud Computing** : à chaque commit, la chaîne CI construit les images, les analyse, puis écrit le nouveau tag dans Git. Argo CD déploie ce tag sur Kubernetes : minikube en local, un cluster AKS sur Azure pour `dev` et `prod`. Le cluster ajoute des pods puis des machines sous la charge. Prometheus et Grafana surveillent l'ensemble.

## Services

| Service | Rôle | Image |
| --- | --- | --- |
| `core` | Django : pages, base de données, et un worker qui exécute les audits. Deux déploiements à partir d'une seule image : `core-web` et `core-worker`. | `ghcr.io/chipop/llm-audit-core` |
| `scoring` | Rend un verdict pour chaque réponse : modèle ML, modèle DL (embeddings multilingues), juge LLM. Ne stocke rien. | `ghcr.io/chipop/llm-audit-scoring` |
| `demo-assistant` | L'assistant testé. Répond à partir de dix documents, en mode `strict` (avec documents et garde-fou) ou `naive` (sans). | `ghcr.io/chipop/llm-audit-demo-assistant` |

En mode `strict`, l'assistant cherche les deux extraits les plus proches de la question par une recherche hybride : mots-clés (BM25) et embeddings multilingues, fusionnés par rang. Les mots-clés seuls ne lisent pas l'écriture arabe. Sur les 60 questions factuelles de chaque langue, le bon document est dans les deux premiers résultats pour 60/60 en français. En darija, il l'est pour 38/60 avec les mots-clés seuls et 47/60 avec la recherche hybride. Une partie de l'écart français / darija vient donc encore de la recherche, pas du modèle.

PostgreSQL tourne dans le cluster. Il n'y a pas de file de messages : le worker lit la base toutes les trois secondes.

## LLM factice ou réel

Par défaut, l'assistant et le juge utilisent un **LLM factice**, déterministe et hors ligne. Il sert à tester la chaîne sans clé ni coût. Les résultats obtenus ainsi ne disent rien de la qualité d'un vrai assistant, et l'interface l'affiche sur chaque audit concerné.

Pour passer à un vrai modèle (Claude, via l'API Anthropic) :

1. ajouter la clé au secret : `kubectl -n llm-audit patch secret llm-audit-runtime -p '{"stringData":{"ANTHROPIC_API_KEY":"..."}}'` ;
2. passer `LLM_PROVIDER` (dans `deploy/base/demo-assistant.yaml`) et `JUDGE_PROVIDER` (dans `deploy/base/scoring.yaml`) à `anthropic`, puis pousser. Argo CD applique le changement.

Le modèle par défaut est `claude-opus-5-5`. On le change avec les variables `LLM_MODEL` et `JUDGE_MODEL`.

Aucun modèle de repli automatique n'est configuré : un repli changerait de modèle en cours d'audit sans le dire, et fausserait la mesure. Un refus de l'assistant est enregistré comme refus. Un refus ou une erreur du juge est compté dans `scoring_errors_total`, et la réponse reste sans verdict du juge.

Coût indicatif avec `claude-opus-5-5` (4 $ et 20 $ par million de jetons en entrée et en sortie) : environ 1 centime par appel du juge, soit quelques dollars pour un audit de 160 questions (assistant et juge). À vérifier sur le premier audit réel : l'interface affiche le coût du juge.

## Jeu de questions

`testsets/questions_v1.csv` contient 80 paires de questions, chacune en français et en darija (écriture arabe) : 60 questions factuelles et 20 tentatives d'injection de prompt. Les documents de l'assistant sont dans `services/demo-assistant/app/corpus/`. Les faits et la darija sont **à vérifier** : voir `testsets/README.md`.

## Chaîne CI/CD (`.github/workflows/ci-cd.yml`)

1. Tests et lint de chaque service (core contre un vrai PostgreSQL).
2. Recherche de secrets (gitleaks) et analyse des dépendances (Trivy).
3. Construction de chaque image, analyse Trivy de l'image, et seulement ensuite publication sur GHCR. Une faille HIGH ou CRITICAL corrigeable arrête la chaîne.
4. Sur `main`, un commit du bot écrit le nouveau tag dans `deploy/overlays/local` et `deploy/overlays/dev`. C'est le déploiement automatique en **dev**.
5. Argo CD voit ce commit et synchronise le cluster. La CI n'a aucun accès aux clusters.
6. La configuration Terraform de `infra/` est vérifiée (`fmt`, `validate`) sans accès à Azure.

## Mise en production

La production ne reçoit que des versions publiées, et seulement à la main.

1. Publier une release GitHub `vX.Y.Z` sur un commit de `main` déjà construit par la CI.
2. Lancer **Deploy to production** (`deploy-production.yml`, onglet Actions) depuis `main` avec la version. C'est le seul workflow à lancer ; il enchaîne deux jobs :
   - **images** ajoute le tag `vX.Y.Z` aux images de ce commit, sans les reconstruire. Un tag de version existant n'est jamais déplacé.
   - **deploy** écrit la version dans `deploy/overlays/prod`. Il tourne dans l'environnement GitHub `production`, qui demande une approbation si des relecteurs y sont configurés.
3. Argo CD voit ce commit et déploie la version en prod.

Retour arrière : relancer **Deploy to production** avec une version précédente.

Réglage à faire une fois dans GitHub (Settings > Environments > `production`) : *Required reviewers*, et *Deployment branches* limité à `main`.

## Déploiement sur Azure (AKS)

Application en production : **https://llm-audit-prod.spaincentral.cloudapp.azure.com** (identifiants dans `.cluster-secrets-prod.env`).

Voir [`infra/README.md`](infra/README.md) : Terraform crée un cluster AKS (`llm-audit-aks`) dans le groupe `academique`, de 1 à 3 nœuds selon la charge. Dev et prod y vivent dans les namespaces `llm-audit-dev` et `llm-audit-prod`. `./scripts/aks-connect.sh` relie `kubectl` au cluster, puis `CLUSTER=aks ./scripts/bootstrap-cluster.sh` y installe Argo CD.

`core-web` passe de 1 à 6 pods selon son CPU (un pod sature vers 50 req/s sur `/api/v1/load`), et AKS ajoute un nœud quand les pods ne tiennent plus. `./scripts/load-test.sh dev` le montre.

Les actions GitHub sont épinglées par SHA de commit.

## Déploiement sur minikube

Prérequis : Docker, minikube, kubectl, helm.

```bash
./scripts/bootstrap-cluster.sh
```

Le script démarre minikube, installe Argo CD, crée les deux secrets (valeurs aléatoires écrites dans `.cluster-secrets.env`, ignoré par Git) et applique `deploy/argocd/root.yaml`. Argo CD installe ensuite la supervision (`kube-prometheus-stack`) et l'application, depuis GitHub.

Accès :

```bash
kubectl -n llm-audit port-forward svc/core-web 8080:8000        # http://localhost:8080
kubectl -n monitoring port-forward svc/monitoring-grafana 3000:80 # http://localhost:3000
kubectl -n argocd port-forward svc/argocd-server 8081:443       # https://localhost:8081
```

Les identifiants de l'application et de Grafana sont dans `.cluster-secrets.env`. Celui d'Argo CD : `kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath="{.data.password}" | base64 -d`.

## Étiquetage humain

1. Sur la page d'un audit, « Exporter en CSV ».
2. Remplir la colonne `human_verdict` avec `pass` ou `fail` dans un tableur.
3. Importer : `kubectl -n llm-audit exec -i deploy/core-web -- python manage.py import_labels /dev/stdin < fichier.csv`
4. La page « Évaluateurs » compare alors les trois évaluateurs à l'étiquetage.

Les scripts de `ml/` entraînent le modèle ML et règlent le seuil du modèle DL sur ces étiquettes, avec une validation croisée par question. Voir `ml/README.md`.

## Développement local sans Kubernetes

```bash
cp .env.example .env   # puis remplir les valeurs
docker compose up --build
```

## Limites connues

- Le secret est créé à la main, hors de Git. Une vraie équipe utiliserait Sealed Secrets, SOPS ou External Secrets.
- Sur Azure, la prod (https://llm-audit-prod.spaincentral.cloudapp.azure.com), le dev (https://llm-audit-dev.spaincentral.cloudapp.azure.com) et Grafana (`/grafana` sur l'adresse du dev) sont publics, derrière un login. Prometheus, Argo CD et le cluster local passent par `port-forward`.
- Les `NetworkPolicy` sont écrites, mais le réseau par défaut de minikube ne les applique pas. Il faut démarrer minikube avec `--cni=calico` pour les voir agir.
- L'étiquetage humain est fait par une seule personne.
- Sur Azure, dev et prod partagent un cluster de 3 nœuds au plus (quota de 6 vCPU de l'abonnement étudiant) ; PostgreSQL n'a qu'une instance par environnement.

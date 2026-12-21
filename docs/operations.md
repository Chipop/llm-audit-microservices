# Exploitation

## Ordre de déploiement

Argo CD applique l'application `llm-audit` par vagues :

1. vague 0 : PostgreSQL (StatefulSet avec volume persistant) ;
2. vague 1 : le Job `core-bootstrap`, lancé à chaque synchronisation. Il applique les migrations, crée ou met à jour le compte administrateur, puis charge le jeu de questions. Il est idempotent ;
3. vague 2 : `core-web`, `core-worker`, `scoring`, `demo-assistant`.

Le `ServiceMonitor` et la `PrometheusRule` ont besoin des CRD de Prometheus Operator. Ils portent l'option `SkipDryRunOnMissingResource`, et l'application réessaie la synchronisation tant que l'application `monitoring` ne les a pas installées.

## Secrets

Deux secrets sont créés par `scripts/bootstrap-cluster.sh`, hors de Git, dans chaque cluster (minikube, dev, prod), avec des valeurs différentes par environnement :

- `llm-audit/llm-audit-runtime` : `DJANGO_SECRET_KEY`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `ADMIN_USERNAME`, `ADMIN_PASSWORD`, et plus tard `ANTHROPIC_API_KEY` ;
- `monitoring/grafana-admin` : `admin-user`, `admin-password`.

Django refuse de démarrer sans `DJANGO_SECRET_KEY` et `DJANGO_ALLOWED_HOSTS`.

## Supervision

- Prometheus lit `/metrics` sur `core-web`, `scoring` et `demo-assistant`, et le port 9100 du worker.
- Le tableau Grafana « LLM-Audit » est un fichier JSON dans `deploy/base/dashboards/`. Kustomize le place dans une ConfigMap que Grafana charge seul.
- Alertes (`deploy/base/monitoring.yaml`) : cible injoignable, plus de 5 % d'erreurs 5xx sur `core-web`, audit en échec, erreurs d'un évaluateur. Alertmanager est désactivé sur minikube : les alertes sont visibles dans Prometheus et Grafana.

## Images

Chaque image est construite, analysée par Trivy, puis publiée sur GHCR avec le SHA du commit pour tag. Les paquets GHCR doivent être publics pour que minikube les télécharge sans identifiants. Sinon, il faut un `imagePullSecret`.

## Sécurité des conteneurs

Utilisateur non root numérique (10001), système de fichiers racine en lecture seule avec `/tmp` en `emptyDir`, aucune capacité Linux, profil seccomp par défaut. Le modèle DL est téléchargé à la construction de l'image `scoring` et lu sans réseau à l'exécution.

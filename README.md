# LLM-Audit — plateforme cloud-native GitOps

Socle d'une future plateforme d'évaluation de la fiabilité et de la sécurité des assistants IA employés par les services publics.

Cette première itération privilégie l'infrastructure : des microservices Django déployables, une chaîne CI/CD sécurisée, GitOps avec Argo CD et l'observabilité Prometheus/Grafana. Les capacités métier d'audit LLM seront développées ensuite.

## Architecture initiale

| Service | Responsabilité future | Port local |
| --- | --- | --- |
| `auth-service` | Authentification et émission de jetons | 8001 |
| `users-service` | Profils, rôles et organisations | 8002 |
| `audit-service` | Orchestration des évaluations LLM | 8003 |
| `reports-service` | Restitution et export des résultats | 8004 |

Chaque service possède son image, son déploiement et sa base logique. À ce stade, les API exposent uniquement `/health/live`, `/health/ready` et `/api/v1/meta` : c'est volontairement un squelette sans domaine métier.

```text
Commit → GitHub Actions (tests + Semgrep + Trivy + image) → registre OCI
       → mise à jour du tag dans k8s/overlays/production
       → Argo CD synchronise Kubernetes
       → Prometheus collecte /metrics → Grafana visualise
```

## Démarrage local

1. Copier `.env.example` vers `.env` et adapter les secrets de développement.
2. Lancer `docker compose up --build`.
3. Initialiser les schémas Django (une fois par base de microservice) :

   ```powershell
   'auth-service','users-service','audit-service','reports-service' | ForEach-Object { docker compose exec $_ python manage.py migrate --noinput }
   ```

4. Tester par exemple `http://localhost:8001/health/live`.

Les métriques Prometheus sont disponibles sur `/metrics`; Prometheus sur `http://localhost:9090` et Grafana sur `http://localhost:3000` (identifiants locaux définis dans `.env`).

## Déploiement GitOps

1. Créer un cluster Kubernetes et installer Argo CD, Prometheus Operator et Grafana (voir `docs/operations.md`).
2. Remplacer les deux URL de dépôt `REPLACE_ME` dans les manifests Argo CD par votre organisation et le nom du dépôt.
3. Appliquer `kubectl apply -f argocd/bootstrap/root-application.yaml`.
4. Dans GitHub, autoriser les workflows à écrire dans le dépôt et à publier des packages. Au premier push sur `main`, le workflow renseigne le registre et le tag immuable dans l'overlay de production ; ce commit est la demande de déploiement GitOps.

Les manifests sont délibérément séparés en `base` et `overlays/production` pour que l'état déclaré du cluster reste versionné dans Git.

## Vérifications utiles

```powershell
docker compose config
kubectl kustomize k8s/overlays/production
kubectl diff -k k8s/overlays/production
```

Ne jamais stocker de secret de production dans ce dépôt : utiliser External Secrets, Sealed Secrets ou les secrets de votre plateforme Kubernetes.

# Exploitation et sécurité

## Pré-requis cluster

- Un contrôleur Ingress et un émetteur de certificats (cert-manager) selon l'environnement.
- Argo CD installé dans le namespace `argocd`.
- `kube-prometheus-stack` (Prometheus Operator + Grafana) installé avant les `ServiceMonitor`.
- Un mécanisme de secrets : External Secrets Operator, Vault ou Sealed Secrets. Les valeurs de démonstration ne doivent pas être appliquées en production.
- Une instance PostgreSQL managée ou opérée séparément. Le secret `llm-audit-runtime` doit contenir `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_USER`, `POSTGRES_PASSWORD` et `DJANGO_SECRET_KEY`.

## Bootstrap GitOps

Les applications Argo CD sont déclarées sous `argocd/bootstrap`. Le root application surveille ce répertoire et crée les applications métier. Chaque application surveille ensuite l'overlay Kubernetes correspondant.

```powershell
kubectl apply -f argocd/bootstrap/root-application.yaml
argocd app list
```

Le namespace de destination est créé par le manifest `k8s/base/namespace.yaml`. Le mode `automated` active `prune` et `selfHeal` : Git fait autorité sur les ressources suivies.

## CI/CD

`.github/workflows/ci-cd.yml` s'exécute sur push et pull request :

1. exécute les tests Django et les contrôles Ruff ;
2. analyse le dépôt avec Semgrep et les dépendances/images avec Trivy ;
3. construit et publie les images sur `main` ;
4. met à jour le tag SHA dans le manifeste de production.

Pour rendre l'étape de publication disponible, configurez les permissions GitHub Actions `contents: write` et `packages: write`. Protégez `main` avec revue obligatoire. Argo CD ne reçoit aucune clé de déploiement dans le workflow : il tire son état depuis Git.

## Alertes recommandées

Les `PrometheusRule` fournis signalent les services indisponibles et les réponses HTTP 5xx. Configurez Alertmanager avec votre canal d'astreinte avant une mise en production.

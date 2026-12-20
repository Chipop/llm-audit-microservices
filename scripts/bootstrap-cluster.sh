#!/usr/bin/env bash
# One-time setup of a cluster for LLM-Audit: installs Argo CD, creates the two
# secrets, then hands over to Git. Secrets are generated here and written to
# .cluster-secrets.env (ignored by Git).
#
#   ./scripts/bootstrap-cluster.sh               local minikube (started if needed)
#   CLUSTER=aks ./scripts/bootstrap-cluster.sh   any existing cluster in the current
#                                                kubectl context, e.g. Azure AKS
set -euo pipefail
cd "$(dirname "$0")/.."

if [ "${CLUSTER:-minikube}" = minikube ]; then
  minikube status >/dev/null 2>&1 || minikube start --driver=docker --cpus=6 --memory=10240 --disk-size=40g
else
  echo "Using the current kubectl context: $(kubectl config current-context)"
fi

helm repo add argo https://argoproj.github.io/argo-helm >/dev/null
helm repo update >/dev/null
helm upgrade --install argocd argo/argo-cd --version 10.20.12 \
  --namespace argocd --create-namespace \
  --set dex.enabled=false --set notifications.enabled=false --wait

gen() { openssl rand -hex 24; }
if [ ! -f .cluster-secrets.env ]; then
  cat > .cluster-secrets.env <<ENV
DJANGO_SECRET_KEY=$(gen)
POSTGRES_USER=llm_audit
POSTGRES_PASSWORD=$(gen)
ADMIN_USERNAME=admin
ADMIN_PASSWORD=$(openssl rand -hex 8)
GRAFANA_ADMIN_USER=admin
GRAFANA_ADMIN_PASSWORD=$(openssl rand -hex 8)
ENV
fi
set -a; . ./.cluster-secrets.env; set +a

kubectl create namespace llm-audit --dry-run=client -o yaml | kubectl apply -f -
kubectl create namespace monitoring --dry-run=client -o yaml | kubectl apply -f -
kubectl -n llm-audit create secret generic llm-audit-runtime \
  --from-literal=DJANGO_SECRET_KEY="$DJANGO_SECRET_KEY" \
  --from-literal=POSTGRES_USER="$POSTGRES_USER" \
  --from-literal=POSTGRES_PASSWORD="$POSTGRES_PASSWORD" \
  --from-literal=ADMIN_USERNAME="$ADMIN_USERNAME" \
  --from-literal=ADMIN_PASSWORD="$ADMIN_PASSWORD" \
  --dry-run=client -o yaml | kubectl apply -f -
kubectl -n monitoring create secret generic grafana-admin \
  --from-literal=admin-user="$GRAFANA_ADMIN_USER" \
  --from-literal=admin-password="$GRAFANA_ADMIN_PASSWORD" \
  --dry-run=client -o yaml | kubectl apply -f -

kubectl apply -f deploy/argocd/root.yaml
echo "Argo CD now syncs deploy/argocd/apps from GitHub."
echo "Logins are in .cluster-secrets.env"

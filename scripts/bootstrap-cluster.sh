#!/usr/bin/env bash
# One-time setup of a cluster for LLM-Audit: installs Argo CD, creates the two
# secrets, then hands over to Git. Secrets are generated here and written to a
# file ignored by Git: .cluster-secrets.env (minikube) or .cluster-secrets-<env>.env.
#
#   ./scripts/bootstrap-cluster.sh                       local minikube (started if needed)
#   CLUSTER=vm ENV=dev ./scripts/bootstrap-cluster.sh    the dev k3s VM made by infra/
#   CLUSTER=vm ENV=prod ./scripts/bootstrap-cluster.sh   the prod k3s VM
# For a VM, run scripts/vm-connect.sh <env> first and export the KUBECONFIG it
# prints: the current kubectl context must be llm-audit-<env>.
set -euo pipefail
cd "$(dirname "$0")/.."

if [ "${CLUSTER:-minikube}" = minikube ]; then
  minikube status >/dev/null 2>&1 || minikube start --driver=docker --cpus=6 --memory=10240 --disk-size=40g
  root=deploy/argocd/root.yaml
  secrets_file=.cluster-secrets.env
else
  case "${ENV:-}" in
    dev|prod) ;;
    *) echo "Set ENV=dev or ENV=prod with CLUSTER=vm." >&2; exit 1 ;;
  esac
  context=$(kubectl config current-context)
  if [ "$context" != "llm-audit-${ENV}" ]; then
    echo "The current kubectl context is '$context', not 'llm-audit-${ENV}'. Refusing to install ${ENV} there." >&2
    echo "Run: ./scripts/vm-connect.sh ${ENV}, then export the KUBECONFIG it prints." >&2
    exit 1
  fi
  echo "Using kubectl context ${context}"
  root=deploy/argocd/root-${ENV}.yaml
  secrets_file=.cluster-secrets-${ENV}.env
fi

helm repo add argo https://argoproj.github.io/argo-helm >/dev/null
helm repo update >/dev/null
helm upgrade --install argocd argo/argo-cd --version 10.20.12 \
  --namespace argocd --create-namespace \
  --set dex.enabled=false --set notifications.enabled=false \
  --set applicationSet.replicas=0 --wait

gen() { openssl rand -hex 24; }
if [ ! -f "$secrets_file" ]; then
  cat > "$secrets_file" <<ENV
DJANGO_SECRET_KEY=$(gen)
POSTGRES_USER=llm_audit
POSTGRES_PASSWORD=$(gen)
ADMIN_USERNAME=admin
ADMIN_PASSWORD=$(openssl rand -hex 8)
GRAFANA_ADMIN_USER=admin
GRAFANA_ADMIN_PASSWORD=$(openssl rand -hex 8)
ENV
fi
set -a; . "./$secrets_file"; set +a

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

kubectl apply -f "$root"
echo "Argo CD now syncs the applications of $root from GitHub."
echo "Logins are in $secrets_file"

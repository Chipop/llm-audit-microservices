#!/usr/bin/env bash
# One-time setup of a cluster for LLM-Audit: installs Argo CD, creates the
# secrets, then hands over to Git. Secrets are generated here and written to
# files ignored by Git (mode 600): .cluster-secrets.env (minikube), or
# .cluster-secrets-dev.env and .cluster-secrets-prod.env (AKS).
#
#   ./scripts/bootstrap-cluster.sh                local minikube (started if needed)
#   CLUSTER=aks ./scripts/bootstrap-cluster.sh    the AKS cluster made by infra/aks
# For AKS, run scripts/aks-connect.sh first and export the KUBECONFIG it prints:
# the current kubectl context must be llm-audit-aks.
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077

case "${CLUSTER:-minikube}" in
  minikube)
    minikube status >/dev/null 2>&1 || minikube start --driver=docker --cpus=6 --memory=10240 --disk-size=40g
    root=deploy/argocd/root.yaml
    envs="llm-audit:.cluster-secrets.env"
    grafana_from=.cluster-secrets.env
    ;;
  aks)
    context=$(kubectl config current-context)
    if [ "$context" != "llm-audit-aks" ]; then
      echo "The current kubectl context is '$context', not 'llm-audit-aks'. Refusing to install there." >&2
      echo "Run: ./scripts/aks-connect.sh, then export the KUBECONFIG it prints." >&2
      exit 1
    fi
    echo "Using kubectl context ${context}"
    root=deploy/argocd/root-aks.yaml
    envs="llm-audit-dev:.cluster-secrets-dev.env llm-audit-prod:.cluster-secrets-prod.env"
    grafana_from=.cluster-secrets-prod.env
    ;;
  *) echo "CLUSTER must be minikube or aks." >&2; exit 1 ;;
esac

helm repo add argo https://argoproj.github.io/argo-helm >/dev/null
helm repo update argo >/dev/null
helm upgrade --install argocd argo/argo-cd --version 10.20.12 \
  --namespace argocd --create-namespace \
  --set dex.enabled=false --set notifications.enabled=false \
  --set applicationSet.replicas=0 --wait

gen() { openssl rand -hex 24; }
# Creates the file on first run; adds keys introduced later (kept on re-runs,
# so passwords never change under a running database).
ensure_secrets_file() {
  local file=$1
  [ -f "$file" ] || : > "$file"
  chmod 600 "$file"
  add() { grep -q "^$1=" "$file" || echo "$1=$2" >> "$file"; }
  add DJANGO_SECRET_KEY "$(gen)"
  add POSTGRES_USER llm_audit
  add POSTGRES_PASSWORD "$(gen)"
  add ADMIN_USERNAME admin
  add ADMIN_PASSWORD "$(openssl rand -hex 8)"
  add GRAFANA_ADMIN_USER admin
  add GRAFANA_ADMIN_PASSWORD "$(openssl rand -hex 8)"
  add LOAD_TEST_TOKEN "$(gen)"
}

for pair in $envs; do
  ns=${pair%%:*}; file=${pair#*:}
  ensure_secrets_file "$file"
  (
    set -a; . "./$file"; set +a
    kubectl create namespace "$ns" --dry-run=client -o yaml | kubectl apply -f -
    kubectl -n "$ns" create secret generic llm-audit-runtime \
      --from-literal=DJANGO_SECRET_KEY="$DJANGO_SECRET_KEY" \
      --from-literal=POSTGRES_USER="$POSTGRES_USER" \
      --from-literal=POSTGRES_PASSWORD="$POSTGRES_PASSWORD" \
      --from-literal=ADMIN_USERNAME="$ADMIN_USERNAME" \
      --from-literal=ADMIN_PASSWORD="$ADMIN_PASSWORD" \
      --from-literal=LOAD_TEST_TOKEN="$LOAD_TEST_TOKEN" \
      --dry-run=client -o yaml | kubectl apply -f -
  )
done

(
  set -a; . "./$grafana_from"; set +a
  kubectl create namespace monitoring --dry-run=client -o yaml | kubectl apply -f -
  kubectl -n monitoring create secret generic grafana-admin \
    --from-literal=admin-user="$GRAFANA_ADMIN_USER" \
    --from-literal=admin-password="$GRAFANA_ADMIN_PASSWORD" \
    --dry-run=client -o yaml | kubectl apply -f -
)

kubectl apply -f "$root"
echo "Argo CD now syncs the applications of $root from GitHub."
echo "Logins: $(for p in $envs; do printf '%s ' "${p#*:}"; done)(Grafana: $grafana_from)"

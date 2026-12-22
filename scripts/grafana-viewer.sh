#!/usr/bin/env bash
# Creates (or resets) the read-only Grafana account "viewer" on AKS, to share with
# people who only look at the dashboards. Its password is generated once and kept
# in .cluster-secrets-prod.env (GRAFANA_VIEWER_PASSWORD).
#   KUBECONFIG=~/.kube/llm-audit-aks.yaml ./scripts/grafana-viewer.sh
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
secrets=.cluster-secrets-prod.env port=13078
[ "$(kubectl config current-context)" = llm-audit-aks ] || { echo "kubectl is not on llm-audit-aks: run scripts/aks-connect.sh" >&2; exit 1; }
grep -q '^GRAFANA_VIEWER_PASSWORD=' "$secrets" || echo "GRAFANA_VIEWER_PASSWORD=$(openssl rand -hex 12)" >> "$secrets"
set -a; . "./$secrets"; set +a

kubectl -n monitoring port-forward svc/monitoring-grafana "$port:80" >/dev/null &
trap 'kill %1 2>/dev/null' EXIT
for _ in $(seq 1 20); do curl -s -o /dev/null "localhost:$port/grafana/api/health" && break; sleep 1; done

# Credentials go through stdin and a config on a file descriptor, never the command line.
api() { curl -sS -o /dev/null -w '%{http_code}' -K <(printf 'user = "%s:%s"\n' "$GRAFANA_ADMIN_USER" "$GRAFANA_ADMIN_PASSWORD") \
  -H 'Content-Type: application/json' -X "$1" "http://localhost:$port/grafana/api$2" --data @-; }
viewer_role() { curl -sS -K <(printf 'user = "viewer:%s"\n' "$GRAFANA_VIEWER_PASSWORD") \
  "http://localhost:$port/grafana/api/user/orgs" | jq -r 'if type == "array" then .[0].role else empty end'; }

role=$(viewer_role)
if [ -z "$role" ]; then
  id=$(curl -sS -K <(printf 'user = "%s:%s"\n' "$GRAFANA_ADMIN_USER" "$GRAFANA_ADMIN_PASSWORD") \
    "http://localhost:$port/grafana/api/users/lookup?loginOrEmail=viewer" | jq -r '.id // empty')
  if [ -n "$id" ]; then
    code=$(jq -n '{password: env.GRAFANA_VIEWER_PASSWORD}' | api PUT "/admin/users/$id/password")
  else
    code=$(jq -n '{name: "Viewer", login: "viewer", password: env.GRAFANA_VIEWER_PASSWORD}' | api POST /admin/users)
  fi
  [ "$code" = 200 ] || { echo "Grafana answered $code" >&2; exit 1; }
  role=$(viewer_role)
fi
[ "$role" = Viewer ] || { echo "The viewer account has role '${role:-none}', expected Viewer" >&2; exit 1; }
echo "Grafana account viewer is ready (role: $role). Password: GRAFANA_VIEWER_PASSWORD in $secrets"

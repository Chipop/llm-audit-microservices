#!/usr/bin/env bash
# Writes ~/.kube/llm-audit-aks.yaml for the AKS cluster made by infra/aks.
# kubectl then signs in with your az login (Entra ID, through kubelogin).
# The API only answers the addresses in admin_cidrs: after an IP change,
# re-export TF_VAR_admin_cidrs and run terraform apply in infra/aks.
set -euo pipefail
rg=${RESOURCE_GROUP:-academique}
name=${CLUSTER_NAME:-llm-audit-aks}
kubeconfig="$HOME/.kube/llm-audit-aks.yaml"
mkdir -p "$HOME/.kube"
az aks get-credentials -g "$rg" -n "$name" -f "$kubeconfig" --overwrite-existing >/dev/null
kubelogin convert-kubeconfig -l azurecli --kubeconfig "$kubeconfig"
chmod 600 "$kubeconfig"
KUBECONFIG="$kubeconfig" kubectl get nodes
echo
echo "export KUBECONFIG=$kubeconfig"

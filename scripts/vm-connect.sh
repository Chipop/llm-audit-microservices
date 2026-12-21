#!/usr/bin/env bash
# Connects kubectl to the k3s VM of one environment, without opening the
# Kubernetes API to the internet:
#   1. waits for the VM's first boot (cloud-init) to finish,
#   2. copies its kubeconfig to ~/.kube/llm-audit-<env>.yaml, context llm-audit-<env>,
#   3. opens an SSH tunnel from 127.0.0.1:<port> to the API (dev 16443, prod 26443).
#
#   ./scripts/vm-connect.sh dev
#   export KUBECONFIG=~/.kube/llm-audit-dev.yaml
set -euo pipefail
cd "$(dirname "$0")/.."

env="${1:-}"
case "$env" in
  dev) port=16443 ;;
  prod) port=26443 ;;
  *) echo "Usage: $0 dev|prod" >&2; exit 1 ;;
esac

ip=$(terraform -chdir="infra/envs/${env}" output -raw public_ip)
user=$(terraform -chdir="infra/envs/${env}" output -raw admin_username)
name="llm-audit-${env}"
kubeconfig="${HOME}/.kube/${name}.yaml"
ssh_opts=(-o StrictHostKeyChecking=accept-new -o ConnectTimeout=10)

echo "Waiting for the first boot of ${name} (${ip}) to finish..."
ssh "${ssh_opts[@]}" "${user}@${ip}" "cloud-init status --wait >/dev/null; sudo test -f /etc/rancher/k3s/k3s.yaml" || {
  echo "k3s is not installed on ${name}. Check: ssh ${user}@${ip} sudo tail -50 /var/log/cloud-init-output.log" >&2
  exit 1
}

mkdir -p "${HOME}/.kube"
umask 077
ssh "${ssh_opts[@]}" "${user}@${ip}" "sudo cat /etc/rancher/k3s/k3s.yaml" \
  | sed -e "s#https://127.0.0.1:6443#https://127.0.0.1:${port}#" \
        -e "s/: default\$/: ${name}/" > "${kubeconfig}"

if nc -z 127.0.0.1 "${port}" 2>/dev/null; then
  echo "Tunnel already open on 127.0.0.1:${port}."
else
  ssh "${ssh_opts[@]}" -f -N -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 \
    -L "127.0.0.1:${port}:127.0.0.1:6443" "${user}@${ip}"
  echo "Tunnel open on 127.0.0.1:${port} (stop it with: pkill -f 'L 127.0.0.1:${port}:')."
fi

KUBECONFIG="${kubeconfig}" kubectl get nodes
echo
echo "Now run:  export KUBECONFIG=${kubeconfig}"

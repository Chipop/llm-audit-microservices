#!/usr/bin/env bash
# Load test of core-web on the AKS cluster, run from your machine.
#
#   ./scripts/load-test.sh dev                       default steps: 20 to 150 req/s, 60 s each
#   ./scripts/load-test.sh prod "30,60,120" 90       custom steps (req/s) and seconds per step
#
# It starts a Job in the environment's namespace (the load_test command of the
# core image), which calls /api/v1/load through the core-web Service, so the
# requests spread over every core-web pod. Each request costs 10 ms of CPU, so
# one pod (0.5 CPU) saturates at about 50 req/s. While it runs, this script
# prints what scales: the HPA's core-web pods, Pending pods and AKS nodes.
# Needs KUBECONFIG from scripts/aks-connect.sh.
set -euo pipefail
env=${1:-}
case "$env" in dev|prod) ;; *) echo "Usage: $0 <dev|prod> [rates] [seconds-per-step]" >&2; exit 1 ;; esac
rates=${2:-20,40,60,80,100,120,150}
step=${3:-60}
ns=llm-audit-$env
steps=$(echo "$rates" | tr ',' '\n' | grep -c .)
deadline=$(( steps * step + 300 ))

image=$(kubectl -n "$ns" get deploy core-web -o jsonpath='{.spec.template.spec.containers[0].image}')
if ! kubectl -n "$ns" exec deploy/core-web -- python -c "import audit.load" >/dev/null 2>&1; then
  echo "$ns runs $image, which has no /api/v1/load yet. Deploy a newer image first." >&2
  exit 1
fi

job=load-test-$(date +%H%M%S)
kubectl -n "$ns" apply -f - >/dev/null <<YAML
apiVersion: batch/v1
kind: Job
metadata:
  name: $job
  labels: {app.kubernetes.io/name: load-test}
spec:
  backoffLimit: 0
  activeDeadlineSeconds: $deadline
  ttlSecondsAfterFinished: 3600
  template:
    metadata:
      labels: {app.kubernetes.io/name: load-test, llm-audit/load-test: "true"}
    spec:
      restartPolicy: Never
      securityContext:
        runAsNonRoot: true
        runAsUser: 10001
        runAsGroup: 10001
        seccompProfile: {type: RuntimeDefault}
      containers:
        - name: load-test
          image: $image
          command: ["python", "manage.py", "load_test", "--url", "http://core-web:8000/api/v1/load",
                    "--rps", "$rates", "--step-seconds", "$step"]
          envFrom:
            - configMapRef: {name: core-config}
            - secretRef: {name: llm-audit-runtime}
          resources:
            requests: {cpu: 250m, memory: 128Mi}
            limits: {cpu: "1", memory: 256Mi}
          securityContext:
            allowPrivilegeEscalation: false
            readOnlyRootFilesystem: true
            capabilities: {drop: [ALL]}
          volumeMounts:
            - {name: tmp, mountPath: /tmp}
      volumes:
        - {name: tmp, emptyDir: {}}
YAML
echo "Job $ns/$job: steps $rates req/s, $step s each (about $(( steps * step / 60 )) min)."
echo "time      HPA pods (cur/want)  CPU vs target  core-web running/pending  nodes"
while :; do
  state=$(kubectl -n "$ns" get job "$job" -o jsonpath='{.status.succeeded}{.status.failed}' 2>/dev/null || true)
  hpa=$(kubectl -n "$ns" get hpa core-web -o jsonpath='{.status.currentReplicas}/{.status.desiredReplicas}  {.status.currentMetrics[0].resource.current.averageUtilization}%/{.spec.metrics[0].resource.target.averageUtilization}%' 2>/dev/null || true)
  running=$(kubectl -n "$ns" get pods -l app.kubernetes.io/name=core-web --field-selector=status.phase=Running --no-headers 2>/dev/null | wc -l | tr -d ' ')
  pending=$(kubectl -n "$ns" get pods -l app.kubernetes.io/name=core-web --field-selector=status.phase=Pending --no-headers 2>/dev/null | wc -l | tr -d ' ')
  nodes=$(kubectl get nodes --no-headers 2>/dev/null | grep -c ' Ready' || true)
  printf '%s  %-20s %-14s %-25s %s\n' "$(date +%H:%M:%S)" "${hpa%% *}" "${hpa##* }" "$running/$pending" "$nodes"
  [ -n "$state" ] && break
  sleep 15
done
echo
kubectl -n "$ns" logs "job/$job"

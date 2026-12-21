#!/usr/bin/env bash
# Prints the manifest digest of a public GHCR image, or nothing if the tag does not exist.
#   scripts/ghcr-digest.sh chipop/llm-audit-core v1.2.0
set -euo pipefail
repo="$1" tag="$2"

token=$(curl -fsS "https://ghcr.io/token?scope=repository:${repo}:pull" | jq -r .token)
accept="application/vnd.oci.image.index.v1+json, application/vnd.oci.image.manifest.v1+json"
accept="${accept}, application/vnd.docker.distribution.manifest.list.v2+json, application/vnd.docker.distribution.manifest.v2+json"

headers=$(curl -sS -I -H "Authorization: Bearer ${token}" -H "Accept: ${accept}" \
  "https://ghcr.io/v2/${repo}/manifests/${tag}" | tr -d '\r')
if ! head -n1 <<<"$headers" | grep -q " 200"; then
  exit 0
fi
awk 'tolower($1) == "docker-content-digest:" {print $2}' <<<"$headers"

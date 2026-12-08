#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
# shellcheck source=versions.env
source versions.env
CLUSTER_NAME=langfuse-apim-foundry
# A kubeconfig of our own: no command here can reach any other cluster.
export KUBECONFIG="$PWD/.kube/config"
k() { kubectl --context "kind-$CLUSTER_NAME" "$@"; }
h() { helm --kube-context "kind-$CLUSTER_NAME" "$@"; }
# secret NAMESPACE NAME KEY: print a decoded value, or nothing if there is none.
secret() {
  k -n "$1" get secret "$2" --ignore-not-found -o "go-template={{with index .data \"$3\"}}{{. | base64decode}}{{end}}"
}
# run_job NAME: run deploy/NAME.yaml afresh and print its last log line.
run_job() {
  k -n demo delete job "$1" --ignore-not-found --wait=true >/dev/null
  k apply -f "deploy/$1.yaml" >/dev/null
  if ! k -n demo wait --for=condition=complete "job/$1" --timeout=120s >/dev/null; then
    k -n demo logs "job/$1" >&2
    return 1
  fi
  k -n demo logs "job/$1" | tail -n 1
}

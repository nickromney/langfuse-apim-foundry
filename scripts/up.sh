#!/usr/bin/env bash
# shellcheck source=scripts/common.sh
source "$(dirname "$0")/common.sh"
mkdir -p .kube
# Not grep -q: it stops reading at the first match, kind dies of SIGPIPE when it
# lists a second cluster, and pipefail reports no match.
if ! kind get clusters | grep -Fx "$CLUSTER_NAME" >/dev/null; then
  kind create cluster --name "$CLUSTER_NAME" --config deploy/kind.yaml --wait 120s
else
  kind export kubeconfig --name "$CLUSTER_NAME"
fi

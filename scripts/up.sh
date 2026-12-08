#!/usr/bin/env bash
# shellcheck source=scripts/common.sh
source "$(dirname "$0")/common.sh"
mkdir -p .kube
if ! kind get clusters | grep -Fxq "$CLUSTER_NAME"; then
  kind create cluster --name "$CLUSTER_NAME" --config deploy/kind.yaml --wait 120s
else
  kind export kubeconfig --name "$CLUSTER_NAME"
fi

#!/usr/bin/env bash
# shellcheck source=scripts/common.sh
source "$(dirname "$0")/common.sh"
kind delete cluster --name "$CLUSTER_NAME"

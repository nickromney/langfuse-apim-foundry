#!/usr/bin/env bash
# shellcheck source=scripts/common.sh
source "$(dirname "$0")/common.sh"
evidence=".evidence/$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$evidence"
pids=()
trap 'kill "${pids[@]}" 2>/dev/null || true' EXIT
forward() { # NAMESPACE SERVICE PORTS
  local log="$evidence/forward-$1.txt"
  # kubectl directly: killing a backgrounded k() would leave its kubectl running.
  kubectl --context "kind-$CLUSTER_NAME" -n "$1" port-forward "svc/$2" "$3" > "$log" 2>&1 &
  pids+=($!)
  for _ in $(seq 1 30); do
    if grep -q '^Forwarding' "$log"; then return; fi
    if ! kill -0 "${pids[${#pids[@]}-1]}" 2>/dev/null; then break; fi
    sleep 1
  done
  cat "$log" >&2
  return 1
}
forward langfuse langfuse-web 13100:3000
forward foundry foundry 13101:8000

run_job demo > "$evidence/demo.json"
run_job probe > "$evidence/probe.json"
# Service account tokens are projected, so any Secret here would be a leak.
k get secrets -n demo -o name > "$evidence/secrets.txt"
k get secrets -n observability -o name >> "$evidence/secrets.txt"
LANGFUSE_SECRET_KEY=$(secret langfuse langfuse-runtime init-project-secret-key) \
  python3 scripts/check.py "$evidence" | tee "$evidence/summary.txt"

#!/usr/bin/env bash
# shellcheck source=scripts/common.sh
source "$(dirname "$0")/common.sh"
k apply -f deploy/namespaces.yaml
scripts/secrets.sh

mkdir -p .cache
# LANGFUSE_CHART names a local chart directory to use instead of the release.
chart=${LANGFUSE_CHART:-.cache/langfuse-stack-$LANGFUSE_CHART_VERSION.tgz}
if [[ -z "${LANGFUSE_CHART:-}" ]]; then
  genuine() { echo "$LANGFUSE_CHART_SHA256  $1" | shasum -a 256 -c - >/dev/null 2>&1; }
  # A cached chart that is not whole is downloaded again, and a download replaces
  # it only once its checksum is right.
  if ! genuine "$chart"; then
    curl -fsSL -o "$chart.part" \
      "https://github.com/nickromney/langfuse/releases/download/v$LANGFUSE_CHART_VERSION/${chart##*/}"
    if ! genuine "$chart.part"; then
      echo "The downloaded chart does not match LANGFUSE_CHART_SHA256 in versions.env" >&2
      exit 1
    fi
    mv -f "$chart.part" "$chart"
  fi
fi
h upgrade --install langfuse "$chart" -n langfuse -f deploy/langfuse-values.yaml --wait --timeout 15m

# The gateway trusts this cluster's service account tokens, so its policies
# need the cluster's public signing keys.
k get --raw /.well-known/openid-configuration > .cache/openid.json
k get --raw /openid/v1/jwks > .cache/jwks.json
python3 scripts/render_gateway.py .cache/openid.json .cache/jwks.json > .cache/apim.json
config_map() { # NAMESPACE NAME FILE
  k -n "$1" create configmap "$2" --from-file="$3" --dry-run=client -o yaml | k apply -f -
}
config_map gateway apim-config .cache/apim.json
config_map foundry foundry-config config/foundry.json
k apply -f deploy/gateway.yaml -f deploy/foundry.yaml -f deploy/collector.yaml
# Restart: none of them reloads its configuration or a rebuilt image.
for target in gateway/apim foundry/foundry observability/otel-collector; do
  k -n "${target%/*}" rollout restart "deployment/${target#*/}"
done
for target in gateway/apim foundry/foundry observability/otel-collector; do
  k -n "${target%/*}" rollout status "deployment/${target#*/}" --timeout=3m
done

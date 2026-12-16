#!/usr/bin/env bash
# Generate credentials in the cluster, keeping any that already exist.
# shellcheck source=scripts/common.sh
source "$(dirname "$0")/common.sh"
umask 077
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
apply_secret() { # NAMESPACE NAME DIRECTORY
  k -n "$1" create secret generic "$2" --from-file="$3" --dry-run=client -o yaml | k apply -f - >/dev/null
}

mkdir "$tmp/langfuse" "$tmp/otlp" "$tmp/identity"
for key in postgres-password nextauth-secret salt encryption-key clickhouse-password redis-auth \
  blob-account-key init-user-password init-project-secret-key s3-access-key-id s3-secret-access-key; do
  value=$(secret langfuse langfuse-runtime "$key")
  if [[ -z "$value" ]]; then
    value=$(openssl rand -hex 32)
    # Langfuse does not start unless the project secret key has this prefix.
    if [[ "$key" == init-project-secret-key ]]; then value=sk-lf-$value; fi
  fi
  printf %s "$value" > "$tmp/langfuse/$key"
done
if [[ "$(cat "$tmp/langfuse/init-project-secret-key")" != sk-lf-* ]]; then
  echo 'init-project-secret-key must start with sk-lf-. Recreate the cluster: make down e2e' >&2
  exit 1
fi
printf 'postgresql://langfuse:%s@langfuse-postgres:5432/langfuse' \
  "$(cat "$tmp/langfuse/postgres-password")" > "$tmp/langfuse/database-url"
apply_secret langfuse langfuse-runtime "$tmp/langfuse"

# Only the gateway gets the Langfuse key.
printf 'Basic %s' "$(printf 'pk-lf-demo:%s' "$(cat "$tmp/langfuse/init-project-secret-key")" |
  base64 | tr -d '\n')" > "$tmp/otlp/basic-auth"
apply_secret gateway langfuse-otlp-auth "$tmp/otlp"

# The key the gateway signs its managed identity tokens with.
secret gateway apim-identity private.pem > "$tmp/identity/private.pem"
[[ -s "$tmp/identity/private.pem" ]] ||
  openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out "$tmp/identity/private.pem" 2>/dev/null
apply_secret gateway apim-identity "$tmp/identity"

#!/usr/bin/env bash
# shellcheck source=scripts/common.sh
source "$(dirname "$0")/common.sh"
echo 'Langfuse: http://localhost:3000  user: admin@example.test  password:'
secret langfuse langfuse-runtime init-user-password
echo
k -n langfuse port-forward svc/langfuse-web 3000:3000

#!/usr/bin/env bash
# Build the simulators at their pinned commits, or from a local checkout named
# by APIM_SIMULATOR_SRC or AIFOUNDRY_SIMULATOR_SRC.
# shellcheck source=scripts/common.sh
source "$(dirname "$0")/common.sh"
simulator() {
  docker build -t "lab/$1:pinned" \
    --build-arg "PYTHON_BUILD_IMAGE=$PYTHON_IMAGE" --build-arg "PYTHON_RUNTIME_IMAGE=$PYTHON_IMAGE" \
    "${3:-https://github.com/nickromney/$1.git#$2}"
}
simulator apim-simulator "$APIM_SIMULATOR_REF" "${APIM_SIMULATOR_SRC:-}"
simulator aifoundry-simulator "$AIFOUNDRY_SIMULATOR_REF" "${AIFOUNDRY_SIMULATOR_SRC:-}"
docker build -t lab/demo:dev app
kind load docker-image --name "$CLUSTER_NAME" lab/apim-simulator:pinned lab/aifoundry-simulator:pinned lab/demo:dev

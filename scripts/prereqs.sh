#!/usr/bin/env bash
# Check for everything the other scripts need. Changes nothing.
# Does not source common.sh, so that it also runs on a machine with no tools.
set -euo pipefail

REQUIRED='curl docker helm kind kubectl openssl python3 shasum'
OPTIONAL='ruff shellcheck yamllint'
MEMORY_GB=6
missing=()

# Stop a mise shim installing the tool it is asked about.
export MISE_AUTO_INSTALL=0 MISE_EXEC_AUTO_INSTALL=0 MISE_NOT_FOUND_AUTO_INSTALL=0

usage() {
  printf '%s\n' \
    "Usage: ${0##*/} [-h|--help]" \
    '' \
    "Check that the tools this repository needs are installed and that Docker is" \
    "running. Changes nothing. Exits 1 if anything required is missing." \
    '' \
    "Required: $REQUIRED" \
    "Optional: $OPTIONAL (for make lint)"
}

# Run the tool rather than look for it: a mise or asdf shim can be on PATH with
# no version behind it.
works() {
  case "$1" in
    helm) helm version ;;
    kind) kind version ;;
    kubectl) kubectl version --client ;;
    openssl) openssl version ;;
    *) "$1" --version ;;
  esac >/dev/null 2>&1
}

have() { command -v "$1" >/dev/null 2>&1; }

hint() {
  case "$1" in
    curl | openssl | shasum) echo "install $1 with your system's package manager" ;;
    docker) echo 'https://docs.docker.com/get-started/get-docker/' ;;
    *)
      local package=$1
      if [[ "$1" == python3 ]]; then package=python; fi
      if have mise && [[ "$1" != yamllint ]]; then
        echo "mise use --global $package"
      elif have brew; then
        echo "brew install $package"
      else
        echo "install $package with your system's package manager"
      fi
      ;;
  esac
}

fail() { # NAME REASON HINT
  echo "FAIL $1 ($2)"
  missing+=("$1: $3")
}

check_tools() {
  local tool
  echo 'Required:'
  for tool in $REQUIRED; do
    if works "$tool"; then echo "OK   $tool"; else fail "$tool" 'missing or not working' "$(hint "$tool")"; fi
  done
}

check_docker() {
  local bytes
  if ! works docker; then return; fi
  if ! docker buildx version >/dev/null 2>&1; then
    fail 'docker buildx' missing 'https://github.com/docker/buildx#installing'
  fi
  if ! bytes=$(docker info --format '{{.MemTotal}}' 2>/dev/null) || [[ ! "$bytes" =~ ^[1-9][0-9]*$ ]]; then
    fail 'docker daemon' 'not running' 'start Docker'
  elif ((bytes < MEMORY_GB * 1000000000)); then
    echo "WARN docker memory (less than $MEMORY_GB GB; the cluster alone uses about 4 GB)"
  else
    echo 'OK   docker daemon'
  fi
}

check_optional() {
  local tool
  echo
  echo 'Optional, for make lint:'
  for tool in $OPTIONAL; do
    if works "$tool"; then echo "OK   $tool"; else echo "WARN $tool (missing): $(hint "$tool")"; fi
  done
}

case "${1:-}" in
  '') ;;
  -h | --help) usage; exit 0 ;;
  *) usage >&2; exit 2 ;;
esac

check_tools
check_docker
check_optional
echo
if ((${#missing[@]} > 0)); then
  echo 'To fix:'
  printf '  %s\n' "${missing[@]}"
  exit 1
fi
echo 'Ready for make e2e'

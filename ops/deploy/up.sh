#!/usr/bin/env bash
# Compatibility wrapper for the single managed Operations deployment entry.
# Examples:
#   ./ops/deploy/up.sh --image one-creator/oc-app:0119
#   ./ops/deploy/up.sh --image one-creator/hermes-agent:cc
#   ./ops/deploy/up.sh --all --features all
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."

ops_python="${OC_OPS_PYTHON:-python3}"
if ! "$ops_python" -c 'import yaml' >/dev/null 2>&1; then
  ops_venv=".gen/ops-venv"
  if [ ! -x "$ops_venv/bin/python" ]; then
    "$ops_python" -m venv "$ops_venv"
  fi
  "$ops_venv/bin/python" -m pip install --disable-pip-version-check \
    --requirement ops/requirements.txt
  ops_python="$ops_venv/bin/python"
fi

exec "$ops_python" ops/deploy/oc.py apply --confirm-apply "$@"

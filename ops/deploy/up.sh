#!/usr/bin/env bash
# Compatibility wrapper for the single managed Operations deployment entry.
# Examples:
#   ./ops/deploy/up.sh
#   ./ops/deploy/up.sh --features all
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
exec python3 ops/deploy/oc.py apply --confirm-apply "$@"

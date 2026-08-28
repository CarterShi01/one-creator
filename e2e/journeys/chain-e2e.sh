#!/usr/bin/env bash
# Compatibility entry point for the former permanent-card chain test.
# The golden harness owns isolated fixtures, receipts, cleanup, and terminal checks.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec python3 "$HERE/../golden/run.py" --journey all --mode full "$@"

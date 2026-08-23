#!/usr/bin/env bash
# Storage custody hard gate: catalog, red fixtures, seams, migration and backup.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
PYTHON_BIN="${PYTHON:-$ROOT/.venv/bin/python}"
export PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}"

"$PYTHON_BIN" "$HERE/validate_layout.py"
"$PYTHON_BIN" "$HERE/validate_layout.py" --selftest
for test_file in "$HERE"/selftest_*.py; do
  echo "== ${test_file#"$ROOT/"} =="
  "$PYTHON_BIN" "$test_file"
done

echo "== Storage custody selftests: all green =="

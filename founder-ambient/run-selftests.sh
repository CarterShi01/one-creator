#!/usr/bin/env bash
# run-selftests.sh — founder-ambient 自检矩阵(同 brain-mcp/run-selftests.sh 体例)。
# CI 与本地都跑这个;任何 selftest 非 0 即红。
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
fail=0

run() { echo "── $1"; python3 "$2" || fail=1; echo; }

run "schema/逻辑 selftest"      "$HERE/scripts/selftest_ambient.py"
run "不变式 validator"          "$HERE/scripts/validate.py"
run "oc-ambient MCP selftest"   "$HERE/../oc-ambient/selftest.py"

if [ "$fail" -ne 0 ]; then echo "❌ founder-ambient selftests FAILED"; exit 1; fi
echo "✅ founder-ambient selftests passed"

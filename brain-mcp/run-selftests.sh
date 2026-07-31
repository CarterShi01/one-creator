#!/usr/bin/env bash
# brain-mcp selftest runner — gate for the OC first-party MCP layer.
#
# Why this exists: until now NONE of brain-mcp/selftest_*.py was gated in CI (only
# adr-validate + workflow-validate were). That is exactly how the reflux v1→v2 drift +
# a dead `route_task` / dangling `think_route_task` doc-ref slipped through unnoticed.
# This runner makes the selftests a hard gate.
#
# Vendor awareness: some selftests import `hermes_cli` (the native Hermes lib, which lives
# in vendor/hermes-agent — gitignored / re-cloned, absent on a bare CI runner). This runner
# auto-detects vendor:
#   - vendor present  → run ALL selftests (full coverage; what the container / dev box does).
#   - vendor absent   → run the VENDOR-FREE subset (pure-Python modules: reflux / persona /
#                       planreq / persona / reflux / memory / notebook / projector / projects / team).
#                       This is the set that covers the control-plane + learning modules where
#                       drift actually happened, and runs anywhere with zero setup.
#
# Exit non-zero if ANY selected selftest fails.
#
# Usage:  bash brain-mcp/run-selftests.sh
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"   # brain-mcp/
ROOT="$(cd "$HERE/.." && pwd)"
TESTDIR="$HERE/tests"                                  # restructure: selftests 集中到 brain-mcp/tests/

# restructure: 把 brain-mcp 根入 PYTHONPATH → tests/ 下的 `import _paths` 可解析(_paths 再把子目录全入 path)。
export PYTHONPATH="$HERE:${PYTHONPATH:-}"

# Resolve vendor (same default as the selftests: ../vendor/hermes-agent).
VENDOR="${OC_HERMES_SRC:-$ROOT/vendor/hermes-agent}"
if [ -d "$VENDOR/hermes_cli" ]; then
  export OC_HERMES_SRC="$VENDOR"
  MODE="full (vendor at $VENDOR)"
  mapfile -t TESTS < <(ls "$TESTDIR"/selftest_*.py "$TESTDIR"/selftest.py 2>/dev/null | sort -u)
else
  MODE="vendor-free subset (no hermes_cli — bare CI / no container)"
  VENDOR_FREE=(selftest_housekeeping_records selftest_memory selftest_notebook selftest_persona selftest_planreq
               selftest_projector selftest_projects selftest_records selftest_run_outcomes selftest_reflux selftest_team
               selftest_layering selftest_platform selftest_hermes_contract
               selftest_reachability selftest_mounts)
  VENDOR_FREE+=(selftest_context_read selftest_handbook)
  VENDOR_FREE+=(selftest_task_policy selftest_task_store)
  VENDOR_FREE+=(selftest_task_authorities selftest_task_runtime selftest_task_api)
  VENDOR_FREE+=(selftest_task_direct_e2e)
  VENDOR_FREE+=(selftest_task_hermes_adapter)
  VENDOR_FREE+=(selftest_task_snapshot)
  VENDOR_FREE+=(selftest_task_outcomes)
  VENDOR_FREE+=(selftest_workitem_store selftest_workitem_service selftest_workitem_root selftest_workitem_api
                selftest_workitems_projection)
  TESTS=()
  for t in "${VENDOR_FREE[@]}"; do TESTS+=("$TESTDIR/$t.py"); done
fi

echo "== brain-mcp selftests :: $MODE =="
fail=0
for t in "${TESTS[@]}"; do
  name="$(basename "$t")"
  if timeout 120 python3 "$t" >/tmp/oc-selftest.out 2>&1; then
    echo "✅ $name"
  else
    echo "❌ $name"
    sed 's/^/     /' /tmp/oc-selftest.out | tail -15
    fail=1
  fi
done

if [ "$fail" -ne 0 ]; then
  echo "== brain-mcp selftests: FAILED =="
  exit 1
fi
echo "== brain-mcp selftests: all green =="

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
# Also runs tools/script/selftest_*.py (2026-08-11, ADR 0112 收尾复查— see the
# block below for why: that gap is exactly what let a serious kanban-migration bug
# hide unnoticed).
#
# Exit non-zero if ANY selected selftest fails.
#
# Usage:  bash brain-mcp/run-selftests.sh
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"   # brain-mcp/
ROOT="$(cd "$HERE/.." && pwd)"
TESTDIR="$HERE/tests"                                  # restructure: selftests 集中到 brain-mcp/tests/

# ``brain-mcp`` keeps the historical flat imports; the repository root is also
# an application dependency because the remaining compatibility adapters import
# package-qualified ``project.*`` modules.  A selftest is executed by absolute
# path, so its script directory would otherwise hide the current working
# directory and make the full runner disagree with direct test invocation.
export PYTHONPATH="$ROOT:$HERE:${PYTHONPATH:-}"
# `oc_app` is an in-repository application dependency, so the normal local
# gate must use the project environment when it exists.  Keep PYTHON as an
# explicit override and preserve the bare-python fallback for minimal CI
# checkout jobs that have not run `uv sync` yet.
if [ -n "${PYTHON:-}" ]; then
  PYTHON_BIN="$PYTHON"
elif [ -x "$ROOT/.venv/bin/python" ]; then
  PYTHON_BIN="$ROOT/.venv/bin/python"
else
  PYTHON_BIN="python3"
fi
fail=0

# Storage custody boundary is repository-wide (Python + shell + workflow YAML), but this
# runner is the existing first-party hard gate.  Keep both the real scan and its red/green
# fixture here so a parser regression cannot silently turn the scan into a no-op.
if "$PYTHON_BIN" "$ROOT/storage/storage-ops/check_path_boundary.py" \
   && "$PYTHON_BIN" "$ROOT/storage/storage-ops/check_path_boundary.py" --selftest; then
  echo "✅ Storage path boundary"
else
  echo "❌ Storage path boundary"
  fail=1
fi

if "$PYTHON_BIN" "$ROOT/storage/storage-ops/selftest_desk.py"; then
  echo "✅ Central Desk filesystem core"
else
  echo "❌ Central Desk filesystem core"
  fail=1
fi

# This migration phase accepts the terminal Contexture application by its
# eleven first-class Roles.  It intentionally does not require every legacy
# Brain/Cockpit/Runner facade to be retained, but it must prove that the new
# application no longer imports the old domain implementations before they are
# retired.
if "$PYTHON_BIN" "$ROOT/tools/migration/check_oc_app_first_class.py"; then
  echo "✅ OC App first-class migration"
else
  echo "❌ OC App first-class migration"
  fail=1
fi

# OC App owns the terminal Goal/Project implementation.  These are behavior
# contracts (Contexture controller, ObjectDB CAS, resource/approval bridge),
# not reflection comparisons against directories scheduled for removal.
for oc_app_test in "$ROOT/oc_app/tests/check_goal_domain.py" \
                   "$ROOT/oc_app/tests/check_project_domain.py" \
                   "$ROOT/oc_app/tests/check_brain_goal_bridge.py" \
                   "$ROOT/oc_app/tests/check_brain_project_bridge.py" \
                   "$ROOT/oc_app/tests/check_project_intent_domain.py" \
                   "$ROOT/oc_app/tests/check_project_intent_repository.py" \
                   "$ROOT/oc_app/tests/check_project_intent_use_cases.py" \
                   "$ROOT/oc_app/tests/check_project_intent_graph.py" \
                   "$ROOT/oc_app/tests/check_brain_project_intent_bridge.py"; do
  if "$PYTHON_BIN" "$oc_app_test"; then
    echo "✅ $(basename "$oc_app_test")"
  else
    echo "❌ $(basename "$oc_app_test")"
    fail=1
  fi
done

# Workflow shares the same WorkItem/Backlog graph writer.  Keep these outside the
# test-directory mode switch: both are vendor-free and are part of the Storage seam.
for wf_test in "$ROOT/tools/script/selftest_workflow_workitem.py" \
               "$ROOT/tools/script/selftest_workflow_graph.py" \
               "$ROOT/tools/script/selftest_workflow_storage_e2e.py"; do
  if PYTHONPATH="$HERE" "$PYTHON_BIN" "$wf_test"; then
    echo "✅ $(basename "$wf_test")"
  else
    echo "❌ $(basename "$wf_test")"
    fail=1
  fi
done

# Resolve vendor (same default as the selftests: ../vendor/hermes-agent).
VENDOR="${OC_HERMES_SRC:-$ROOT/vendor/hermes-agent}"
if [ -d "$VENDOR/hermes_cli" ]; then
  export OC_HERMES_SRC="$VENDOR"
  MODE="full (vendor at $VENDOR)"
  mapfile -t TESTS < <(ls "$TESTDIR"/selftest_*.py "$TESTDIR"/selftest.py 2>/dev/null | sort -u)
else
  MODE="vendor-free subset (no hermes_cli — bare CI / no container)"
  # `selftest_housekeeping_records` / `selftest_hermes_contract` 已随 ADR 0112 删除,从清单里摘掉。
  VENDOR_FREE=(selftest_memory selftest_notebook selftest_resource_tools selftest_persona selftest_planreq
               selftest_projector selftest_projects selftest_records selftest_reflux selftest_team
               selftest_layering selftest_platform selftest_mcp_contract selftest_surface_registry
               selftest_reachability selftest_mounts)
  VENDOR_FREE+=(selftest_owner_body_resources selftest_disclosure_resources
                selftest_handbook selftest_domain_manifests
                selftest_mutation_contract selftest_team_drafts selftest_disclosure_catalog)
  # Central Desk:principal 隔离、CAS/原子写、Resource 同貌失败。纯 stdlib,裸 CI 必跑。
  VENDOR_FREE+=(selftest_desk_api selftest_desk_resources selftest_memory_resources)
  VENDOR_FREE+=(selftest_object_store selftest_workitem_object_repository
                selftest_workitem_fresh_cut)
  VENDOR_FREE+=(selftest_workitem_service selftest_workitem_backlog_integration
                selftest_workitems_projection selftest_extend_plan)
  VENDOR_FREE+=(selftest_cron)
  VENDOR_FREE+=(selftest_agent_relay)
  # 用户维度(docs/briefs/user-dimension-implementation-plan.md)。全部纯 stdlib,不碰 hermes_cli
  # → 必须进 vendor-free 子集,否则裸 CI 上跑不到,而它们守的恰恰是**跨用户串台**这类
  #   "不报错、只是把 A 的东西给了 B" 的失败。
  VENDOR_FREE+=(selftest_users selftest_principal_ctx selftest_work_dispatch selftest_runner_routing selftest_workflow_producer selftest_reflux_producer selftest_ownership)
  VENDOR_FREE+=(selftest_runner)
  # 运行期存储面(ADR 0097)。纯 stdlib(sqlite3),不碰 hermes_cli → 必须进 vendor-free 子集:
  # 它们守的是真相源的事务/并发/导出往返,裸 CI 上跑不到就等于没有闸。
  VENDOR_FREE+=(selftest_oc_store selftest_oc_export)
  # selftest_sessions 此前**从未被注册**(2026-08-06 发现的既有缺口,ADR 0097 W3 顺手补上)——
  # session_tools 现在也搬进了 oc.db,它守的 owner 隔离/anchor 闭集/正文不落盘三条边界
  # 不能继续裸跑在 CI 之外。
  VENDOR_FREE+=(selftest_sessions)
  # 声明层并发写互斥闸(ADR 0097 W6)。纯 stdlib(threading + atomic_file),不碰 hermes_cli。
  VENDOR_FREE+=(selftest_appliers_locking selftest_projects_registry_locking)
  # 500 件规模性能闸(ADR 0097 W7)。防的是"单测夹具太小、复杂度问题不显形"那类回归
  # ——workitem_dispatch.py:86 记录的 51 板 13 秒事故就是这类问题的真实案例。
  # 2026-08-08 selftest runner coverage pass:这些测试此前存在但没有进裸跑白名单。
  # 它们已逐个确认不依赖 hermes_cli,且守的是结构账本、输入完备性、跨用户隔离、
  # context/memory 投影、人工决策链路等 P0 回归面。
  VENDOR_FREE+=(selftest_architecture selftest_gate_inputs selftest_orphan_fields
                selftest_pending selftest_project_gate selftest_recall_scope
                selftest_scope_exhaustive selftest_store_scope selftest_tool_audit)
  VENDOR_FREE+=(selftest_do_next_manual_ux selftest_projection_board selftest_squad
                selftest_memory_center selftest_memory_migration selftest_runs_projection
                selftest_restructured_paths)
  # Goal/Project/ProjectIntent 的终态行为契约在上方 OC App 测试循环中
  # 执行；不再运行依赖已退役 Citizen reflection 的差异测试。
  TESTS=()
  for t in "${VENDOR_FREE[@]}"; do TESTS+=("$TESTDIR/$t.py"); done
fi

echo "== brain-mcp selftests :: $MODE =="

# ── 依赖预检:让「环境缺件」与「代码回归」在**看到红之前**就分得开 ────────────
#
# 不 skip、只挂横幅。skip 会把真闸悄悄关掉(该装的机器上装了才对);
# 而没有横幅时,缺一个 jsonschema 会一次性染红 6 个测试,和"我刚改坏了 6 处"
# 长得一模一样 —— 2026-08-09 为分辨这一点不得不 `git stash` 跑一遍对照。
# 横幅把那次对照的成本降成一行。
MISSING=""
for m in yaml jsonschema pydantic; do
  "$PYTHON_BIN" -c "import $m" 2>/dev/null || MISSING="$MISSING $m"
done
if [ -n "$MISSING" ]; then
  echo "⚠️  缺依赖:$MISSING —— 下面的红大概率是**环境**不是回归。"
  echo "    装法:pip install$MISSING(声明见 brain-mcp/requirements.txt)"
  echo "    受影响的面:WorkItem 契约校验 · Infra 声明校验 · context artifact 读 ·"
  echo "                一级公民反射面(pydantic:注解的运行期拒绝断言)"
fi

# ── execute selected test set ───────────────────────────────────────────────
for t in "${TESTS[@]}"; do
  name="$(basename "$t")"
  if timeout 120 "$PYTHON_BIN" "$t" >/tmp/oc-selftest.out 2>&1; then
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

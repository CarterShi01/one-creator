#!/usr/bin/env bash
# goal 对象化打样 —— 全量回归。任一红即停。
# 用法:bash docs/briefs/_goal-pilot-regression.sh
set -uo pipefail
cd "$(dirname "$0")/../.."
fail=0
run() { printf '── %-34s' "$1"; shift; if "$@" >/tmp/gp.out 2>&1; then echo "✓"; else echo "✗ rc=$?"; tail -15 /tmp/gp.out; fail=1; fi; }

run "validate_goals"            python3 goal/goal-ops/validate_goals.py
run "validate_domains"          python3 domain/ops/validate_domains.py
run "gen-catalog --check"       python3 domain/ops/gen-domain-capabilities.py --check
run "validate_projects"         python3 project/materialize/model/validate_projects.py
# ★ 2026-08-10 加:bus 落地路径的唯一选测。它此前【不在回归里】,
#   于是自 W1 起一直红着没人知道(capability/ 死路径 · decl_path 少一层 ·
#   9 字 fixture · 中心 Memory 断言过期,四条全被"没人跑"盖住)。
run "appliers selftest"     python3 brain-mcp/usecases/appliers.py --selftest
run "declare_api selftest"      python3 brain-mcp/app/declare_api.py
run "selftest_persona"          python3 brain-mcp/tests/selftest_persona.py
run "selftest_layering"         python3 brain-mcp/tests/selftest_layering.py
run "selftest_domain_manifests" python3 brain-mcp/tests/selftest_domain_manifests.py
run "selftest_context_resources" python3 brain-mcp/tests/selftest_context_resources.py
run "selftest_disclosure_resources" python3 brain-mcp/tests/selftest_disclosure_resources.py
run "validate-adr"              python3 docs/adr/scripts/validate-adr.py
[ -f domain/ops/gen-citizen-manifest.py ] && \
  run "goal manifest --check"   python3 domain/ops/gen-citizen-manifest.py goal --check
[ -f project/manager.py ] && \
  run "project manifest --check" python3 domain/ops/gen-citizen-manifest.py project --check
[ -f brain-mcp/tests/selftest_goal_reflect.py ] && \
  run "selftest_goal_reflect"   python3 brain-mcp/tests/selftest_goal_reflect.py
[ -f domain/ops/selftest_domain_kernel.py ] && \
  run "selftest_domain_kernel"  python3 domain/ops/selftest_domain_kernel.py
[ -f domain/ops/selftest_write_kinds.py ] && \
  run "team schema coverage" python3 team/team-ops/selftest_schema_coverage.py
run "selftest_write_kinds"    python3 domain/ops/selftest_write_kinds.py
run "workitem model"          python3 workitem/workitem-ops/selftest_model.py
run "workitem manager"        python3 workitem/workitem-ops/selftest_manager.py
run "workitem citizen-path"   python3 workitem/workitem-ops/selftest_citizen_path.py
run "project schema coverage" python3 project/project-ops/selftest_schema_coverage.py
run "project lifecycle"       python3 project/project-ops/selftest_lifecycle.py
run "repo root anchors"       python3 brain-mcp/tests/selftest_repo_root_anchors.py

if [ $fail -eq 0 ]; then echo "全绿"; else echo "有红"; exit 1; fi

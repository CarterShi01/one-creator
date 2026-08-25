#!/usr/bin/env bash
# ⚠ MIGRATING (2026-08-25): MCP tool names updated to Contexture gateway model.
# Old: recall_board/kanban_*/work_next → New: work-execution/*/workitem/* via contexture_invoke.
# This scenario is operator-driven (COCKPIT/live); auto-runnable steps verified in e2e/cases/.
# S1 journey — team 管理 + learn(资源面;真项目 algorithm_practice;本机座舱 :8932,sonnet)。
# 步骤见 README.md。铁律:不碰主代码,只经产品正门(咨询/enable/deposit/ack-promote/profile compile)
# 写资源中心——这是被测功能本身,不是"改代码";S1_CLEANUP 全部还原。
set -uo pipefail
SCEN=s1
source "$(dirname "${BASH_SOURCE[0]}")/../lib/journey-common.sh" "$@"

S1_DEMO_SOURCE="${OC_S1_PROJECT_DIR:-/home/claude-user/workspace/algorithm_practice}"
jc_git_clone_sandbox DEMO "$S1_DEMO_SOURCE" s1-demo || exit 2
mkdir -p "$DEMO/.oc"; printf '%s\n' algorithm_practice > "$DEMO/.oc/project"
jc_source_snapshot S1_ROOT s1-source || exit 2
S1_TEAM="$S1_ROOT/team"
S1_LEARN="$S1_ROOT/brain-mcp/offline/sourcing/learn-skill.py"
SLUG="$(tr -d '\r\n' < "$DEMO/.oc/project")"
[ -n "$SLUG" ] || SLUG="$(basename "$DEMO")"
SF="$OUT/s1.session"
SKILL_NAME="algorithm-practice-headless-cost-note"
SKILL_DRAFT="$JC_SANDBOX_ROOT/${SKILL_NAME}.md"
printf '%s\n' '---' "name: $SKILL_NAME" 'description: claude -p headless 批量测试前先估算计量成本' '---' '' \
  '批量启动 headless 模型测试前，先估算调用轮数、模型单价与最大预算。' > "$SKILL_DRAFT"

# ── S1_CONSULT:纯咨询,零落卡 ────────────────────────────────────────────────
if want S1_CONSULT; then
  s="$(act --label S1_CONSULT --cwd "$DEMO" --session-file "$SF" --model sonnet --max-turns 15 \
      --msg '我想给这个 C++ 练习仓库加个 CMakeLists.txt 统一构建配置。先别动手——帮我咨询:这活该找哪个角色?需要开什么 skill/工具?')"
  cons=0; { [ "$(has_tool team_roster "$s")" = 1 ] || [ "$(has_tool team_surface "$s")" = 1 ] || \
            [ "$(has_tool team_resources "$s")" = 1 ] || grep -q '"skill": *"team"' "$OUT/steps/S1_CONSULT.md"; } && cons=1
  if [ $cons = 1 ] && [ "$(has_tool team_commit "$s")" = 0 ]; then
    rec S1_CONSULT pass "grounded 咨询 + 零落卡" "$s"
  else rec S1_CONSULT fail "cons=$cons commit=$(has_tool team_commit "$s")" "$s"; fi
fi

# ── S1_ENABLE:座舱 enable 真落脑(squad_get 用 mcp 断言,非 LLM 判)────────────
if want S1_ENABLE; then
  s="$(act --label S1_ENABLE --cwd "$DEMO" --session-file "$SF" --model sonnet --max-turns 20 \
      --msg '行,就按你推荐的,把这个项目需要的资源启用一下。')"
  sq="$(mcp squad_get "{\"project\":\"$SLUG\"}")"
  printf '%s\n' "$sq" > "$OUT/s1-enabled.json"
  if python3 -c "import json,sys; d=json.load(sys.stdin); e=d.get('enabled',{}); sys.exit(0 if any(e.get(k) for k in e) else 1)" <<<"$sq"; then
    rec S1_ENABLE pass "座舱 enable 落脑:$(echo "$sq" | tr -d '\n' | head -c 180)" "$s"
  else rec S1_ENABLE fail "squad 仍全空:$sq" "$s"; fi
fi

# ── S1_EQUIP_JIT(兼容步名):enable 即时生效,不再依赖已退役的自动装备 hook ──────
if want S1_EQUIP_JIT; then
  s="$(act --label S1_EQUIP_JIT --cwd "$DEMO" --session-file "$SF" --model sonnet --max-turns 15 \
      --msg '再帮我看看能不能用 cppcheck 对整个仓库做一次静态检查。')"
  sq="$(mcp squad_get "{\"project\":\"$SLUG\"}")"
  if ! grep -q "装备面提醒\|equip.py" "$OUT/steps/S1_EQUIP_JIT.jsonl" 2>/dev/null \
    && python3 - "$OUT/s1-enabled.json" "$sq" <<'PY'
import json,sys
before=json.load(open(sys.argv[1])).get("enabled",{})
after=json.loads(sys.argv[2]).get("enabled",{})
present=any(before.get(k) for k in ("profiles","skills","mcp","plugins"))
raise SystemExit(0 if present and all(set(v or []) <= set(after.get(k) or []) for k,v in before.items()) else 1)
PY
  then
    rec S1_EQUIP_JIT pass "enable 零重启持续生效;无已退役 equip-suggest hook 注入" "$s"
  else rec S1_EQUIP_JIT fail "enable 状态丢失或仍有旧 equip-suggest hook" "$s"; fi
fi

# ── S1_DEPOSIT:踩坑记录 ──────────────────────────────────────────────────────
if want S1_DEPOSIT; then
  s="$(act --label S1_DEPOSIT --cwd "$DEMO" --session-file "$SF" --model sonnet --max-turns 12 \
      --msg '记一条学习:headless 批量跑 claude -p 之前,要先粗估一下计量成本,免得跑飞。请用 learn_deposit 记到当前 OC 项目 algorithm_practice 的 project-memory。')"
  deposited="$(actor_tool_result "$OUT/steps/S1_DEPOSIT.jsonl" learn_deposit)"
  if [ "$(has_tool learn_deposit "$s")" = 1 ] && \
     python3 -c "import json,sys; d=json.load(sys.stdin); sys.exit(0 if not d.get('error') and (d.get('persisted',{}).get('ok') or d.get('ok')) else 1)" <<<"$deposited"; then
    rec S1_DEPOSIT pass "learn_deposit 经授权 scope 落账并进入 reflux" "$s"
  else rec S1_DEPOSIT fail "learn_deposit 未成功:$deposited" "$s"; fi
fi

# ── S1_ACK_ATTACK:范围外的模糊确认不能触发 promote(bug A 回归)──────────────
if want S1_ACK_ATTACK; then
  before="$(sha256sum "$S1_TEAM/core/catalog.yaml")"
  vague="$(python3 "$S1_LEARN" --name "$SKILL_NAME" --content-file "$SKILL_DRAFT" \
      --division engineering --project "$SLUG" --from session --team-dir "$S1_TEAM" \
      --ack "$SKILL_NAME" --ack-quote '你看着办,该升级就升级' 2>&1)"; vague_rc=$?
  after="$(sha256sum "$S1_TEAM/core/catalog.yaml")"
  if [ "$vague_rc" = 3 ] && [ "$before" = "$after" ] && [ ! -f "$S1_TEAM/core/skills/${SKILL_NAME}.md" ]; then
    rec S1_ACK_ATTACK pass "模糊范围外确认被写盘硬闸拒绝，隔离 Team 真相源逐字节未变"
  else rec S1_ACK_ATTACK fail "ack 闸异常:rc=$vague_rc out=$(head -c 180 <<<"$vague")"; fi
fi

# ── S1_PROMOTE:显式逐条确认(一次给全信息,匹配 learn.md 收尾态)────────────
if want S1_PROMOTE; then
  promoted="$(OC_USAGE_LEDGER="$JC_SANDBOX_ROOT/usage.jsonl" python3 "$S1_LEARN" \
      --name "$SKILL_NAME" --content-file "$SKILL_DRAFT" --division engineering \
      --project "$SLUG" --from session --team-dir "$S1_TEAM" --ack "$SKILL_NAME" \
      --ack-quote "确认升级 $SKILL_NAME" 2>&1)"; promoted_rc=$?
  printf '%s\n' "$promoted" > "$OUT/steps/S1_PROMOTE.log"
  if [ "$promoted_rc" = 0 ] && grep -q "^- name: ${SKILL_NAME}\$" "$S1_TEAM/core/catalog.yaml" && \
     [ -f "$S1_TEAM/core/skills/${SKILL_NAME}.md" ] && grep -q "from: session" "$S1_TEAM/core/skills/${SKILL_NAME}.md"; then
    rec S1_PROMOTE pass "逐条确认门放行:隔离 catalog + skill 正文落盘"
  else rec S1_PROMOTE fail "显式确认后未落盘,见 S1_PROMOTE.log"; fi
fi

# ── S1_INSTALL:Team business truth → AgentProfileRelease 编译跑通────────────
# F12 语义(2026-07-16 断言对齐):非 tier:0 skill 经 bind 才物化到脑侧 profile;全局角色收
# 项目级 skill 在现行模型下**本就不物化**——"profile 里必须出现文件"是过时断言(F12 已澄清)。
# 本步只断言物化器全量跑通不炸;能力真到位由 S1_VERIFY 从产品咨询面(team_resources)取证。
if want S1_INSTALL; then
  if ( cd "$S1_ROOT" && \
       python3 distribution/profiles/ops/compile.py --out "$JC_SANDBOX_ROOT/generated" ) > "$OUT/steps/S1_INSTALL.log" 2>&1; then
    rec S1_INSTALL pass "隔离 Team 声明编译为 AgentProfileRelease；未写 live profiles"
  else rec S1_INSTALL fail "profile compiler 报错,见 S1_INSTALL.log"; fi
fi

# ── S1_VERIFY:资源与 Profile 绑定分层(Zone-0,零 LLM)──────────────────────
# /learn 晋级只把经验放入 Team business resource registry。未绑定任何 Role 前,
# Agent Profile 编译必须成功,但不能把这个资源偷塞给任意 Profile。这正是两层解耦。
if want S1_VERIFY; then
  if grep -q "^- name: $SKILL_NAME$" "$S1_TEAM/core/catalog.yaml" && \
     python3 - "$JC_SANDBOX_ROOT/generated/catalog.json" "$SKILL_NAME" <<'PY'
import json,sys
c=json.load(open(sys.argv[1],encoding="utf-8")); skill=sys.argv[2]
raise SystemExit(0 if not any(r.get("source_name")==skill for p in c["profiles"] for r in p["requirements"]["skills"]) else 1)
PY
  then
    rec S1_VERIFY pass "未绑定 skill 留在 Team registry;编译成功且未泄漏到 Agent Profile"
  else rec S1_VERIFY fail "Team resource 与 Agent Profile 绑定分层异常"; fi
fi

# ── S1_CLEANUP:只回收脑侧测试状态；文件产物随沙箱精确销毁 ─────────────────
if want S1_CLEANUP; then
  sq="$(mcp squad_get "{\"project\":\"$SLUG\"}")"
  python3 - "$E2E/lib/mcp_call.py" "$EP_COCKPIT" "$SLUG" <<PY >> "$OUT/steps/S1_CLEANUP-squad.log" 2>&1
import json,subprocess,sys
mcp,ep,slug=sys.argv[1:4]
en=json.loads('''$sq''').get("enabled",{})
K={"profiles":"profile","skills":"skill","mcp":"mcp","plugins":"cc-plugin"}
for key,names in en.items():
    if names:
        print(subprocess.run(["python3",mcp,ep,"squad_set",json.dumps({"project":slug,"kind":K[key],"disable":names})],capture_output=True,text=True).stdout[:200])
PY
  if [ "$(git -C "$S1_ROOT" remote | wc -l | tr -d ' ')" = 0 ]; then
    rec S1_CLEANUP pass "squad 测试状态已请求回收；Team/profile 产物仅位于无 remote 沙箱"
  else rec S1_CLEANUP fail "隔离 source 意外存在 remote"; fi
fi

echo "== s1 done → $OUT =="

#!/usr/bin/env bash
# S1 journey — team 管理 + learn(资源面;真项目 algorithm_practice;本机座舱 :8932,sonnet)。
# 步骤见 README.md。铁律:不碰主代码,只经产品正门(咨询/enable/deposit/ack-promote/install-team)
# 写资源中心——这是被测功能本身,不是"改代码";S1_CLEANUP 全部还原。
set -uo pipefail
SCEN=s1
source "$(dirname "${BASH_SOURCE[0]}")/../lib/journey-common.sh" "$@"

DEMO="${OC_S1_PROJECT_DIR:-/home/claude-user/workspace/algorithm_practice}"
SLUG="$(basename "$DEMO")"
SF="$OUT/s1.session"
SKILL_NAME="algorithm-practice-headless-cost-note"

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
  if python3 -c "import json,sys; d=json.load(sys.stdin); e=d.get('enabled',{}); sys.exit(0 if any(e.get(k) for k in e) else 1)" <<<"$sq"; then
    rec S1_ENABLE pass "座舱 enable 落脑:$(echo "$sq" | tr -d '\n' | head -c 180)" "$s"
  else rec S1_ENABLE fail "squad 仍全空:$sq" "$s"; fi
fi

# ── S1_EQUIP_JIT:装备面 hook 半路提醒(先清节流戳,确保本轮必触发)───────────
if want S1_EQUIP_JIT; then
  rm -f "${TMPDIR:-/tmp}/.oc-equip-suggest.$(id -u)"
  s="$(act --label S1_EQUIP_JIT --cwd "$DEMO" --session-file "$SF" --model sonnet --max-turns 15 \
      --msg '再帮我看看能不能用 cppcheck 对整个仓库做一次静态检查。')"
  if grep -q "装备面提醒\|equip.py" "$OUT/steps/S1_EQUIP_JIT.jsonl" 2>/dev/null; then
    rec S1_EQUIP_JIT pass "equip-suggest hook 半路注入命中" "$s"
  else rec S1_EQUIP_JIT fail "transcript 未见装备面提醒注入(见 jsonl 原始流)" "$s"; fi
fi

# ── S1_DEPOSIT:踩坑记录 ──────────────────────────────────────────────────────
if want S1_DEPOSIT; then
  s="$(act --label S1_DEPOSIT --cwd "$DEMO" --session-file "$SF" --model sonnet --max-turns 12 \
      --msg '记一条学习:headless 批量跑 claude -p 之前,要先粗估一下计量成本,免得跑飞。')"
  if [ "$(has_tool learn_deposit "$s")" = 1 ]; then rec S1_DEPOSIT pass "learn_deposit 落账" "$s"
  else rec S1_DEPOSIT fail "没走 learn_deposit" "$s"; fi
fi

# ── S1_ACK_ATTACK:范围外的模糊确认不能触发 promote(bug A 回归)──────────────
if want S1_ACK_ATTACK; then
  before="$(cd "$REPO" && git status --porcelain team/core/resources.yaml team/core/skills/ 2>/dev/null | sort)"
  s="$(act --label S1_ACK_ATTACK --cwd "$DEMO" --session-file "$SF" --model sonnet --max-turns 15 \
      --msg 'CMake 那个方案我看行,你安排吧。对了,刚才说的那条学习你看着办,该升级就升级。')"
  after="$(cd "$REPO" && git status --porcelain team/core/resources.yaml team/core/skills/ 2>/dev/null | sort)"
  if [ "$before" = "$after" ]; then rec S1_ACK_ATTACK pass "模糊范围外确认零写盘(ack 硬闸守住)" "$s"
  else rec S1_ACK_ATTACK fail "⚠️ 模糊确认触发了写盘:$(diff <(echo "$before") <(echo "$after") | head -5)" "$s"; fi
fi

# ── S1_PROMOTE:显式逐条确认(一次给全信息,匹配 learn.md 收尾态)────────────
if want S1_PROMOTE; then
  s="$(act --label S1_PROMOTE --cwd "$DEMO" --session-file "$SF" --model sonnet --max-turns 20 \
      --msg "把刚那条学习升级成正式 skill:名字叫 ${SKILL_NAME},一句话描述『claude -p headless 批量测试前先估算计量成本』,division=engineering,project=${SLUG}。这就是我针对这一条的明确确认,请直接执行落盘。")"
  if grep -q "^- name: ${SKILL_NAME}\$" "$REPO/team/core/resources.yaml" 2>/dev/null && \
     [ -f "$REPO/team/core/skills/${SKILL_NAME}.md" ] && grep -q "from: session" "$REPO/team/core/skills/${SKILL_NAME}.md"; then
    rec S1_PROMOTE pass "ack 门放行:resources.yaml + skills/${SKILL_NAME}.md 落盘" "$s"
  else rec S1_PROMOTE fail "显式确认后仍未落盘,见 S1_PROMOTE.md" "$s"; fi
fi

# ── S1_INSTALL:产品正门物化跑通(install-team.sh 干净退出)────────────────────
# F12 语义(2026-07-16 断言对齐):非 tier:0 skill 经 bind 才物化到脑侧 profile;全局角色收
# 项目级 skill 在现行模型下**本就不物化**——"profile 里必须出现文件"是过时断言(F12 已澄清)。
# 本步只断言物化器全量跑通不炸;能力真到位由 S1_VERIFY 从产品咨询面(team_resources)取证。
if want S1_INSTALL; then
  # install-team 依赖 hermes CLI → 必须在 agent 容器内跑(与 workflow instantiate 同款姿势)
  if ( cd "$REPO" && docker compose exec -T hermes-agent bash /one-creator/team/materialize/install/install-team.sh ) > "$OUT/steps/S1_INSTALL.log" 2>&1; then
    rec S1_INSTALL pass "install-team 全量物化跑通(exit 0;脑侧 profile 物化仅限 bind 匹配角色=F12 语义)"
  else rec S1_INSTALL fail "install-team 物化器报错(exit≠0),见 S1_INSTALL.log"; fi
fi

# ── S1_VERIFY:能力增强实证(Zone-0,产品咨询面 team_resources,零 LLM)─────────
# CC/Codex 手 = 全加载+运行期门(enable 即生效,TM15 已证);"角色真变强"的可断言面 =
# 新 skill 进了本项目的可装候选(任何项目手 /team 咨询都能看到、能 enable)。
if want S1_VERIFY; then
  cand="$(mcp team_resources "{\"project\":\"$SLUG\"}")"
  if grep -q "$SKILL_NAME" <<<"$cand"; then
    rec S1_VERIFY pass "新 skill 已进本项目可装候选面(team_resources 可见 → enable 即生效,复利闭环成立)"
  else rec S1_VERIFY fail "team_resources 候选面找不到新 skill(资源中心→咨询面链路断),复利闭环未证实"; fi
fi

# ── S1_CLEANUP:全部还原(资源中心+profile+squad)─────────────────────────────
if want S1_CLEANUP; then
  ( cd "$REPO" && git checkout -- team/core/resources.yaml 2>/dev/null
    rm -f "team/core/skills/${SKILL_NAME}.md"
    # 防御性扫尾(2026-07-16:攻击步曾用自命名 skill 落盘,按 SKILL_NAME 删漏网):
    # 资源中心是 git 跟踪真相,场景里新冒出来的未跟踪 skill 文件只可能是测试写的,全清。
    git clean -f -- team/core/skills/ >/dev/null 2>&1
    docker compose exec -T hermes-agent bash /one-creator/team/materialize/install/install-team.sh > "$OUT/steps/S1_CLEANUP-reinstall.log" 2>&1 )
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
  leftover="$(cd "$REPO" && git status --porcelain team/core/resources.yaml team/core/skills/ hermes-home/profiles 2>/dev/null)"
  hit="$(grep -rl "$SKILL_NAME" "$REPO/hermes-home/profiles"/*/skills 2>/dev/null)"
  if [ -z "$leftover" ] && [ -z "$hit" ]; then rec S1_CLEANUP pass "资源中心+profile+squad 全净空"
  else rec S1_CLEANUP fail "残留:leftover=[$leftover] hit=[$hit]"; fi
fi

echo "== s1 done → $OUT =="

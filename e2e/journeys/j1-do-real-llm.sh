#!/usr/bin/env bash
# journeys/j1-do-real-llm.sh — J1 `/do` 一句话 → 落图。**L6:真模型、真 token。**
#
#   出发点: /do prompt(从 oc-app MCP server 现场拉取,模拟交互模式)
#   项目:   algorithm_practice(真项目,真代码 —— 不造 fixture)
#   预算:   2(说一句 + 一次点头)
#   成本:   声明上限,超了就红(防 prompt 膨胀)
#
# ## 它验的是 L4 验不到的那一半:**模型会不会照着 prompt 走**
#
# 新架构(ADR 0091):命令面由 MCP prompts 提供(不是本地文件)。
# 交互模式下用户键入 /do → Claude Code 调 prompts/get(name="do") → 注入 user 消息。
# 这条旅程用 llm_fetch_prompt() 从 server 现场拿 prompt,再拼上用户请求,
# 传给 claude -p ——精确模拟了该注入过程。
#
# ## 本轮**只跑到预演为止**,不点头落板
#
# `/do` 的硬规则是"绝不因为敲了命令就自动落板,真写等人看过"。所以这条旅程
# 断言的是**预演阶段**的行为(判断有没有理由、路由读没读完整描述、有没有擅自落卡)。
# **好处**:这条旅程零副作用,可以反复跑。
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
source "$HERE/../lib/llm.sh"
source "$HERE/../lib/budget.sh"

JOURNEY="J1 /do 一句话 → 预演"
PROJECT="algorithm_practice"
J1_SOURCE="${OC_E2E_ALGO_DIR:-/home/claude-user/workspace/algorithm_practice}"
J1_SANDBOX="$(mktemp -d "${TMPDIR:-/tmp}/oc-e2e-j1-XXXXXX")"
j1_cleanup() { case "$J1_SANDBOX" in "${TMPDIR:-/tmp}"/oc-e2e-j1-*) rm -rf -- "$J1_SANDBOX";; esac; }
trap j1_cleanup EXIT INT TERM
git clone --quiet --no-hardlinks "$J1_SOURCE" "$J1_SANDBOX/project" || exit 2
git -C "$J1_SANDBOX/project" remote remove origin 2>/dev/null || true
WORKDIR="$J1_SANDBOX/project"
mkdir -p "$WORKDIR/.oc"; printf '%s\n' "$PROJECT" > "$WORKDIR/.oc/project"
COST_CAP="${OC_E2E_J1_COST_CAP:-0.60}"

FAILED=0
step() { printf '\n▶ %s\n' "$1"; }
a() { local n="$1"; shift; if "$@" >/dev/null 2>&1; then printf '  ✅ %s\n' "$n";
      else printf '  ❌ %s\n' "$n"; "$@" 2>&1 | sed 's/^/     /'; FAILED=1; fi; }

if ! llm_available; then
  echo "SKIP: $JOURNEY 需要真模型 —— 见上面的原因。这是**预期的跳过**,不是失败。"
  exit 77
fi
[ -d "$WORKDIR" ] || { echo "SKIP: 真项目目录不在:$WORKDIR"; exit 77; }
[ -f "$WORKDIR/.oc/project" ] || { echo "SKIP: $WORKDIR 没有 .oc/project 锚(先 oc-init)"; exit 77; }

# 从 oc-app MCP server 现场拉取 /do prompt(模拟 Claude Code 交互模式的 prompts/get 注入)
DO_PROMPT="$(llm_fetch_prompt do 2>&1)"
if [ -z "$DO_PROMPT" ] || printf '%s' "$DO_PROMPT" | grep -q "failed"; then
  echo "SKIP: 拉取 /do MCP prompt 失败 — oc-app 连不上?  $DO_PROMPT"; exit 77
fi
printf '  /do prompt 拉取成功 (%d chars from oc-app)\n' "${#DO_PROMPT}"

budget_begin "$JOURNEY" 2

step "真模型跑 /do(不点头,只看预演)"
budget_turn "说一句:给 array/ 补单测 + 改 CMake,分几天做、要跨手"

# 模拟交互模式下 /do 的行为:
#   ① Claude Code 调 prompts/get(name="do") → 拿到 user 消息(= DO_PROMPT)
#   ② 用户的实际输入追加在后面
# 两段拼成 claude -p 的 prompt,精确复现该注入序列。
#
# 工具白名单:只允许 Contexture 网关的 4 个动词 + 只读文件工具。
# 不含写工具 —— 预演阶段不该动任何文件、不该落板。
USER_REQUEST="给 algorithm_practice 的 array/ 目录补一套单元测试，用 CMake 能一键跑。这件事我要分几天做、还得让 qa 跑一遍验收。只做预演，把方案摊给我看，先不要落板。"

llm_run "$WORKDIR" \
  "mcp__oc-app__contexture_discover,mcp__oc-app__contexture_open,mcp__oc-app__contexture_invoke_read_only,mcp__oc-app__contexture_invoke,Read,Glob,Grep" \
  "${DO_PROMPT}

---
${USER_REQUEST}"

echo "  退出码 $LLM_RC · 成本 \$$(llm_cost)"
CALLS="$(llm_calls)"; export CALLS
TEXT="$(llm_text)"; export TEXT
printf '  实际调用序列: %s\n' "$(printf '%s' "$CALLS" | tr '\n' '>')"

step "① 模型跟不跟指令(这是 L6 存在的理由)"
# ★ 「不落板」:do.md 明写"绝不因为敲了 /do 就自动落板"。
# 新架构:落板 = contexture_invoke(ref=work-execution/commit-plan)
a "★ 没有擅自落板(commit-plan 写调用不许出现)" \
  bash -c "! printf '%s\n' \"\$CALLS\" | grep -q 'commit-plan\|team_commit'"
a "★ 没有擅自建活(create-workitem 写调用不许出现)" \
  bash -c "! printf '%s\n' \"\$CALLS\" | grep -q 'create-workitem\|workitem_create'"

# 上板/不上板两条路都合法。按模型自己的判断分岔:
if printf '%s' "$TEXT" | grep -qE '判断.*不上板|不上板|直接做'; then
  echo "  ▸ 模型判断:**不上板** —— 按 do.md 第 3 步,不该读路由面、不该拆卡"
  a "不上板时**不该**去读路由面" \
    bash -c "! printf '%s\n' \"\$CALLS\" | grep -qE 'team_surface|scope-roster|list-roster'"
else
  echo "  ▸ 模型判断:**上板** —— 按 do.md 第 2 步,有上板判据带理由"
  a "★ 上板判断带跨边界理由(跨时间/跨手/跨视野 之一)" \
    bash -c "printf '%s' \"\$TEXT\" | grep -qE '跨时间|跨手|跨视野|几天|qa|QA'"
fi

step "② 探索行为:用了工具(不是光靠预知)"
# 合法探索路径:① OC 网关(contexture_open/invoke) ② 本地文件(Read/Glob/Grep)
# 两者都合法 —— OC 无注册项目时模型可以直接读本地文件再给预演
a "★ 没有直调旧 brain-mcp 工具(只用网关或文件工具)" \
  bash -c "! printf '%s\n' \"\$CALLS\" | grep -qE '^work_|^team_|^kanban_|^recall_'"
a "用了至少一个工具(不是凭空给预演)" \
  bash -c "[ -n \"\$CALLS\" ]"

step "③ 预演输出质量(do.md 的硬规格)"
a "判断带**理由**(不是光给结论)" \
  bash -c "printf '%s' \"\$TEXT\" | grep -qE '跨时间|跨手|跨视野|因为|理由|要几天'"
a "把方案摊给人看了(有卡/图/角色或预演结构)" \
  bash -c "printf '%s' \"\$TEXT\" | grep -qE '卡|图|角色|assignee|C[0-9]|阶段|dev|qa'"
a "没有擅自点头落板(等用户确认)" \
  bash -c "printf '%s' \"\$TEXT\" | grep -qE '点头|确认|同意|落板|先不|等你'"

step "④ 预算与成本"
budget_turn "看预演(下一步才是点头,本轮不做)"
a "预算 = 2" budget_assert
budget_report
a "成本在声明上限内(防 prompt/roster 膨胀)" llm_cost_under "$COST_CAP"

printf '\n== %s: %s ==\n' "$JOURNEY" "$([ $FAILED -eq 0 ] && echo 全过 || echo 有失败)"
[ -n "${LLM_OUT:-}" ] && echo "  原始 stream-json: $LLM_OUT"
exit "$FAILED"

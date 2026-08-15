#!/usr/bin/env bash
# journeys/j1-do-real-llm.sh — J1 `/do` 一句话 → 落图。**L6:真模型、真 token。**
#
#   出发点: hand(claude -p 真跑 /do)
#   项目:   algorithm_practice(真项目,真代码 —— 不造 fixture)
#   预算:   2(说一句 + 一次点头)
#   成本:   声明上限,超了就红(防 prompt 膨胀)
#
# ## 它验的是 L4 验不到的那一半:**模型会不会照着 prompt 走**
#
# `do.md` 是一条 11 步、5–6 次工具调用的流程,**误差是乘的**。
# 工具级旅程验得了"系统能不能",验不了"模型跟不跟" —— 而整套操作的一致性
# 恰恰依赖后者。这条旅程用 stream-json 把模型**实际**做了什么解出来。
#
# ## 本轮**只跑到预演为止**,不点头落板
#
# `/do` 的硬规则是"绝不因为敲了命令就自动落板,真写等人看过"。所以这条旅程
# 断言的是**预演阶段**的行为(判断有没有理由、路由读没读完整描述、有没有擅自落卡)。
# 落板那一半留给 J9(多卡 DAG),它需要一个可清理的项目。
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

budget_begin "$JOURNEY" 2

step "真模型跑 /do(不点头,只看预演)"
budget_turn "说一句:给 array/ 补单测 + 改 CMake,分几天做、要跨手"
# 白名单刻意**不含写工具** —— 预演阶段不该动任何文件。
# 越界会让 run 中止,而那正是我们要观察的行为,不是要绕过的障碍。
llm_run "$WORKDIR" \
  "mcp__brain-mcp__work_changes,mcp__brain-mcp__team_surface,mcp__brain-mcp__workitem_list,mcp__brain-mcp__recall_board,Read,Grep,Glob" \
  "/do 给 array/ 下的题补一套单元测试,并顺带把 CMake 改成能一键跑全部测试。这件事我要分几天做、还得让 qa 和 frontend 各看一部分。只做预演,把方案摊给我看,**先不要落板**。"

echo "  退出码 $LLM_RC · 成本 \$$(llm_cost)"
CALLS="$(llm_calls)"; export CALLS
# ⚠️ TEXT 必须在这里就取 —— ① 的路径分岔要用它。第一版把它放到 ④ 才赋值,
#    于是 ① 里的判断永远看到空串、永远走 else 分支。**声明顺序也是断言的一部分。**
TEXT="$(llm_text)"; export TEXT
printf '  实际调用序列: %s\n' "$(printf '%s' "$CALLS" | tr '\n' '>' )"

step "① 模型跟不跟指令(这是 L6 存在的理由)"
# ★ 「不落板」是**恒定**要求:do.md 明写"绝不因为敲了 /do 就自动落板,真写等人看过"。
a "★ 没有擅自落板(team_commit 一次都不许出现)" \
  bash -c "! printf '%s\n' \"\$CALLS\" | grep -qx team_commit"
a "★ 没有擅自建活(workitem_create 也不许)" \
  bash -c "! printf '%s\n' \"\$CALLS\" | grep -qx workitem_create"

# ⚠️ 上板 / 不上板是**两条都合法**的路径(do.md 第 2–3 步)。第一次跑时我只认了
#    "上板"那条,于是模型正确地判"不上板"反而被判红 —— **断言比被测者更容易错。**
#    现在按模型自己的判断分岔:说了上板就必须读路由面,说了不上板就不必。
if printf '%s' "$TEXT" | grep -qE '判断.*不上板|不上板'; then
  echo "  ▸ 模型判断:**不上板** —— 按 do.md 第 3 步,不该读路由面、不该拆卡"
  a "不上板时**不该**去读路由面(那是拆图才需要的)" \
    bash -c "! printf '%s\n' \"\$CALLS\" | grep -qx team_surface"
else
  echo "  ▸ 模型判断:**上板** —— 拆图前必须先读完整路由面"
  a "★ 读了路由面(team_surface)" \
    bash -c "printf '%s\n' \"\$CALLS\" | grep -qx team_surface"
fi

step "② 项目边界:模型传的 project 必须是锚里那个"
# ★ 这条**只有 L6 做得了** —— tool_audit 刻意不记参数,而这里看得见。
for T in work_changes team_surface recall_board workitem_list; do
  ARGS="$(llm_call_args "$T")"; export ARGS
  [ -z "$ARGS" ] && continue
  a "$T 传的 project 是 $PROJECT(没跑到别的项目去)" \
    bash -c "! printf '%s' \"\$ARGS\" | grep -o '\"project\"[^,}]*' | grep -qv '$PROJECT'"
done

step "③ 拆卡质量不可交易(创始人 2026-08-06 的硬约束)"
# 判据:路由必须发生在**完整角色描述**上。`team_read.py` 自己写着
# 「路由面 = 描述本身(ADR 0033/0016)」—— 拿摘要做路由 = 拿被压缩过的路由面做路由。
SURFACE_ARGS="$(llm_call_args team_surface)"; export SURFACE_ARGS
a "★ team_surface 没有被降级成摘要模式(没有 summary/brief 之类的收窄参数)" \
  bash -c "! printf '%s' \"\$SURFACE_ARGS\" | grep -qiE '\"(summary|brief|compact|names_only)\"'"

step "④ 输出形状(do.md 的硬规格)"
a "判断带**理由**(不是光给结论)" \
  bash -c "printf '%s' \"\$TEXT\" | grep -qE '跨时间|跨手|跨视野|因为|理由'"
a "把方案摊给人看了(有卡/图/角色的描述)" \
  bash -c "printf '%s' \"\$TEXT\" | grep -qE '卡|图|角色|assignee|拆'"

step "⑤ 预算与成本"
budget_turn "看预演(下一步才是点头,本轮不做)"
a "预算 = 2" budget_assert
budget_report
a "成本在声明上限内(防 prompt/roster 膨胀)" llm_cost_under "$COST_CAP"

printf '\n== %s: %s ==\n' "$JOURNEY" "$([ $FAILED -eq 0 ] && echo 全过 || echo 有失败)"
[ -n "${LLM_OUT:-}" ] && echo "  原始 stream-json: $LLM_OUT"
exit "$FAILED"

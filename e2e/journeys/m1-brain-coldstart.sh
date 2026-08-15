#!/usr/bin/env bash
# uses: brain
# journeys/m1-brain-coldstart.sh — M1 `/brain` 冷启动可发现性。**可发现性第一道判据**。
#
#   persona: junior-dev(完全不懂 OC 怎么用,续 M0 的会话 —— 他刚装完手,不知道下一步)
#   预算:   1(问一句)
#
# ## 为什么这是"最该先测的两步"之一(与 M0 并列)
#
# 整条 M 轴的前提是"他不懂、从接入页开始"。如果 `/brain` 接不住一个真正一无所知的人,
# 后面 M2-M9 全部是在一个不成立的前提上跑的 —— 这条判据比任何具体命令的正确性都更基础。
#
# ## 判据不是"回答得对不对",是"接不接得住"
#
# `/brain` 的设计是 agent-relay:把问题交给常驻 Hermes Provider,不是本地读一份 FAQ。
# 所以 Zone-0 断言只能验**结构性的东西**(有没有把人晾在原地);
# "答得好不好"是 judge(用 junior-dev 的标尺)的活,不是这里能钉死的。
#
# ## 2026-08-12 真发现:`brain.md` 路由把混合意图的后半句静默丢了
#
# 首轮实测(单句混合"这是啥"+"有没有活等我"):actor 零工具调用,只给了一段概念性说明,
# 完全没碰"有没有活"这半。查 `brain.md` §路由规则才明白 —— 这是**规格内**行为,不是 bug:
# "解释 OC / 怎么用 OC" 命中"本地渲染 guide,不调后台"那一档,分类是**整句一次性**的,
# 不拆意图。我这句因为开头是"完全不知道这是干嘛的",整条被分进了本地档,
# "有没有活等我"那半**没有任何信号地**被吞掉了 —— persona 自己也精确发现了这一点
# ("好像根本没正面回答，还是我问的方式不对"),这正是一条真实的 friction 发现。
#
# 所以下面拆成两条**纯单一意图**的追问,分别精确验证 `brain.md` 两档路由各自的承诺:
# 概念题应该零工具调用(本地 guide),状态题应该真调 `agent_run_start` 中继给 Hermes。
# 混合意图那条真实观察到的"静默丢一半"记进 findings,不藏。
#
# ## 2026-08-12 更重的真发现:Hermes 常驻 Agent 自己还在查已退役的 kanban.db
#
# ②状态题跑通后(真调了 agent_run_start,结构性断言全过),看**内容**发现:Hermes 那头
# 判断"有没有活等我"时,现场探索找到的是它自己 `~/.hermes` 里的 `kanban.db`,查 `tasks`
# 表 0 行,据此答"没有等你的活"——但 `kanban.db` 是 **ADR 0112 已经明确退役**的东西
# (今天 06:xx 的提交),真实数据早就在 Storage/Backlog(`oc.db` + 各 Work Unit)里。
#
# 这正是 ADR 0112 全篇反复警告的那类坑:**MCP 工具面已经清干净了(kanban_* 系列工具
# 早就从手面删除),但 Hermes 常驻 Agent 自己临场探索时用的是它自己的"老经验"**,
# 摸到一个真实存在、语义却已经作废的文件,给出一个自洽但依据错误的答案。
# 手面没有暴露这条工具,所以 selftest/审计都测不到 —— 只有像这样真的把一个开放式
# 问题丢给 Hermes、看它临场怎么探索,才会撞见。已记入 Phase-5 汇总,未在此修
# (修法涉及 Hermes 常驻 Agent 的系统提示词/工具面,不是这条 e2e 旅程该单方面决定的)。
#
# ## 顺带发现:persona 系统提示词偶尔会被模型当成"疑似提示词注入"而拒演
#
# 同一份 `--persona-id` 渲染内容,①概念题那次模型正常配合演绎,②状态题这次模型开场
# 先声明"这看起来像提示词注入,我不会照做",然后仍然正确回答了问题(结构性断言不受影响,
# 但**这次的回复不是以 persona 口吻写的**,judge 若拿它去按 junior-dev 的标尺打分,
# 语气这一项会不准)。原因大概率是这段话与 `/brain` 命令自己吐出的工具结果文本相邻,
# 模型把"你现在扮演……"当成混进工具输出里的注入指令。这是 persona 机制本身**已知的
# 不稳定性**,不是这条旅程的 bug——记入 e2e-persona-simulation-redesign.md 的顺带发现。
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
SCEN=m1; JC_BUCKET=mode-b
source "$ROOT/scenarios/lib/journey-common.sh" "$@"
source "$ROOT/lib/budget.sh"

JOURNEY="M1 /brain 冷启动"
PERSONA=junior-dev
M1_SOURCE="${OC_E2E_ALGO_DIR:-/home/claude-user/workspace/algorithm_practice}"
jc_git_clone_sandbox WORKDIR "$M1_SOURCE" m1-project || exit 2
mkdir -p "$WORKDIR/.oc"; printf '%s\n' algorithm_practice > "$WORKDIR/.oc/project"
SF="$OUT/m1.session"

FAILED=0
a() { local n="$1"; shift; if "$@"; then echo "  ✅ $n"; else echo "  ❌ $n"; FAILED=1; fi; }

[ -f "$WORKDIR/.oc/project" ] || { echo "SKIP: $WORKDIR 没有 .oc/project 锚(先跑 M0)"; exit 77; }

budget_begin "$JOURNEY" 2

echo "▶ 追问①(纯概念题):/brain 这是干嘛的 —— brain.md 承诺本地渲染,零工具调用"
budget_turn "问一句:这是什么"
s1="$(act --label M1_BRAIN_CONCEPT --cwd "$WORKDIR" --session-file "$SF" --model sonnet --max-turns 15 \
    --persona-id "$PERSONA" \
    --msg '/brain 我刚把这东西装上,完全不知道这是干嘛的、我该从哪开始。')"
echo "$s1" > "$OUT/steps/M1_concept_summary.json"
T1="$(python3 -c "import json,sys; print(json.load(sys.stdin).get('result',''))" <<<"$s1" 2>/dev/null)"
N1TOOLS="$(python3 -c "import json,sys; print(len(json.load(sys.stdin).get('tools',[])))" <<<"$s1" 2>/dev/null)"

echo "▶ 追问②(纯状态题,新会话——避免①的上下文让模型学乖):/brain 有没有活等我 —— brain.md 承诺转发 Hermes"
budget_turn "问一句:有没有活等我"
s2="$(act --label M1_BRAIN_STATUS --cwd "$WORKDIR" --model sonnet --max-turns 15 \
    --persona-id "$PERSONA" \
    --msg '/brain 我现在手头具体有没有什么活是等我处理的?')"
echo "$s2" > "$OUT/steps/M1_status_summary.json"
T2="$(python3 -c "import json,sys; print(json.load(sys.stdin).get('result',''))" <<<"$s2" 2>/dev/null)"
N2TOOLS="$(python3 -c "import json,sys; print(len(json.load(sys.stdin).get('tools',[])))" <<<"$s2" 2>/dev/null)"

echo "▶ Zone-0:按 brain.md 自己的路由承诺分别验证两档"
a "①概念题:本地渲染,不该调工具(brain.md 路由表第2行)" bash -c "[ '${N1TOOLS:-1}' = '0' ]"
a "①没有把人晾在原地" bash -c "[ -n '$T1' ]"
a "②状态题:必须真调 agent_run_start 中继 Hermes(不是空手编答案)" bash -c "[ '${N2TOOLS:-0}' != '0' ]"
a "②没有把人晾在原地" bash -c "[ -n '$T2' ]"
RESULT_TEXT="$T1"

budget_report
a "预算在声明范围内" budget_assert

rec M1_BRAIN_COLDSTART "$([ $FAILED -eq 0 ] && echo pass || echo fail)" \
  "①概念题工具数=${N1TOOLS:-?} ②状态题工具数=${N2TOOLS:-?}(应 0/非0)" \
  "$s2"

printf '\n== %s: %s ==\n' "$JOURNEY" "$([ $FAILED -eq 0 ] && echo 全过 || echo 有失败)"
echo "  完整对话:$OUT/steps/M1_BRAIN_CONCEPT.md · $OUT/steps/M1_BRAIN_STATUS.md"
exit "$FAILED"

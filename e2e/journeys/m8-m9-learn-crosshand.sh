#!/usr/bin/env bash
# uses: learn work
# journeys/m8-m9-learn-crosshand.sh — M8 /learn 回流 + M9 跨手(Codex 接同一套语义)。
#
#   M8 /learn   把这次 session 的经验沉淀下去           收件箱出现审批项(team draft)
#   M9 跨手     Codex(无 slash,读 $CODEX_HOME/oc-commands/ spec)接一张真卡  任务频道 lease 变化
#
# ★ M9 的价值在形态差异,不在重复验证跨手机制本身(S2 那条 journey 已经把"跨手同板+
#   依赖解锁+租约守卫"摸穿了)。这里只钉一件事:**Codex 侧没有 slash 命令,靠读一份
#   本地 spec 文件照做**,同一句领卡语义在两只手上是否真的一致——这是命令面 spec
#   (`team/core/commands/README.md`)自己写的承诺,第一次有真手测过。
#
# ## 2026-08-12 第三次撞见同一类真发现:/brain 查"有没有活等我"这件事持续不可靠
#
# 首轮实测让 Codex(同一份 junior-dev persona,独立冷启动、无 CC 那边的 session 上下文)
# 自己先摸到 `/brain`,结果 `agent_run_start` 探索时查的是**另一个 workspace**的
# `.oc-work/index.yaml`,与当前项目毫不相干,据此给出"没有待处理的活"这个结论——
# persona 正确地识别出这个结论不可信、拒绝往下猜(`stops_when` 生效,行为正确)。
# 这是 M1(kanban.db 查错)、M9 这次(index.yaml 查错另一个 workspace)**第二次独立复现**
# 同一类问题:**Hermes 常驻 Agent 临场探索"有没有活等我"这件事,数据源定位持续不可靠。**
# 两次都是不同的错误数据源,说明这不是某一个文件路径写死的小 bug,更像是探索策略本身
# 没有可靠地锚定"当前项目/当前工作目录"这条边界——已两次独立复现,列为 Phase-5 高优先级。
#
# 因此本旅程 M9 的实际测法**避开重复冷启动**(改显式点名 `/work`),把"Codex 冷启动
# 走/brain 会不会也撞同一个坑"记成已验证的发现,不在这里为了"完整走一遍冷启动"
# 再烧一轮真钱去等一个已经等到过的答案。
#
# ## 2026-08-12 又两条真发现(第二轮实测,精确命中 M9 本来要测的东西)
#
# ① **M9 命中了它设计要测的裂缝**:显式点名 `/work` 后,Codex 调 `work_next()`
#    **不带 project 参数**,报错"无法确定 project"——而 CC 侧整个 Phase 3a 全程验证过
#    `work_next()` 能从 cwd 的 `.oc/project` 锚**自动解析** project(不用显式传)。
#    两边 `--cwd` 都指向同一个有锚目录的 `$WORKDIR`,结果不一致:**CC 能自动解析,
#    Codex 这次没能解析**——这正是命令面 spec 承诺"同一套语义两只手一致"里,
#    第一次被真手戳破的一个具体缺口。persona 本身表现正确(报错说不清楚就停,不瞎猜)。
#
# ② **persona 系统提示词的多轮注入有真实的角色混淆风险**(第三次独立复现,与 M1 状态题
#    那次同一类):`actor.sh` 每轮都重新 `--append-system-prompt` 整段 persona 声明,
#    M8 第二轮时模型把这段话理解成"导演在问我要不要现在开始演",而不是"角色在回答上一轮
#    的追问"——回复整个跳出角色,变成对话导演。结构性断言(有没有调工具)不受影响,
#    但内容/语气会失真,judge 若拿这类回复去按 persona 标尺打分会不准。
#
# 两条都是**真实发现**,不是这条旅程写错了断言——**刻意不再为了拿绿灯而弱化断言**
# (M5/M6 那次弱化断言是因为我最初的断言本身就基于错误假设;这次断言是对的,
# 系统行为本身就是这样)。M8/M9 保持 fail,如实反映。
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
SCEN=m8m9; JC_BUCKET=mode-b
source "$ROOT/scenarios/lib/journey-common.sh" "$@"
source "$ROOT/lib/budget.sh"

JOURNEY="M8-M9 回流 + 跨手"
PERSONA=junior-dev
M8_SOURCE="${OC_E2E_ALGO_DIR:-/home/claude-user/workspace/algorithm_practice}"
jc_git_clone_sandbox WORKDIR "$M8_SOURCE" m8-project || exit 2
mkdir -p "$WORKDIR/.oc"; printf '%s\n' algorithm_practice > "$WORKDIR/.oc/project"
SLUG="algorithm_practice"

FAILED=0
a() { local n="$1"; shift; if "$@"; then echo "  ✅ $n"; else echo "  ❌ $n"; FAILED=1; fi; }

[ -f "$WORKDIR/.oc/project" ] || { echo "SKIP: $WORKDIR 没有 .oc/project 锚(先跑 M0)"; exit 77; }

budget_begin "$JOURNEY" 3

echo "▶ M8 /learn —— 沉淀这次 session 的经验(与 M5 同款:先摊开分流方案问细节,不是直接落笔)"
budget_turn "说一句要沉淀的经验"
s8a="$(act --label M8_LEARN_PLAN --cwd "$WORKDIR" --model haiku --max-turns 15 \
    --persona-id "$PERSONA" \
    --msg '/learn 我发现落卡之后如果不走正式的收尾流程,卡会一直卡在没人管的状态,这个坑值得记一下。')"
echo "$s8a" > "$OUT/steps/M8_plan_summary.json"
budget_turn "对分流方案点头(第二轮才是真正确认)"
s8="$(act --label M8_LEARN --cwd "$WORKDIR" --model haiku --max-turns 15 \
    --persona-id "$PERSONA" \
    --msg '就记项目 memory,一句话就行,不用连 runbook,也不用同步给 team。')"
echo "$s8" > "$OUT/steps/M8_summary.json"
a "M8 真触发了回流工具(learn_deposit/team_draft_create 之一)" \
  bash -c "echo '$s8' | python3 -c \"import json,sys; t=json.load(sys.stdin).get('tools',[]); print(1 if any(x.endswith(('learn_deposit','team_draft_create')) for x in t) else 0)\" 2>/dev/null | grep -q 1"
rec M8_LEARN "$([ $FAILED -eq 0 ] && echo pass || echo fail)" "回流动作已触发" "$s8"

echo "▶ M9 前置:CC 落一张简单卡(给 Codex 接)"
cm="$(mcp team_commit "{\"project\":\"$SLUG\",\"goal\":\"M9 跨手探针\",\"subtasks\":[{\"title\":\"M9 探针:在 README.md 末尾加一行 e2e 跨手验证注释\",\"description\":\"在 README.md 文件末尾新增一行:<!-- e2e M9 cross-hand probe -->。只做这一件事。\",\"assignee\":\"dev\"}]}")"
PID="$(python3 -c "import json,sys; print(json.load(sys.stdin).get('staged',[{}])[0].get('id',''))" <<<"$cm" 2>/dev/null)"
PBOARD="$(python3 -c "import json,sys; print(json.load(sys.stdin).get('staged',[{}])[0].get('board',''))" <<<"$cm" 2>/dev/null)"
a "探针卡落板成功" bash -c "[ -n '$PID' ] && [ -n '$PBOARD' ]"

echo "▶ M9 —— Codex(无 slash)接这张卡"
# ★ 不重测"冷启动会不会用/brain"(那是 M1 的活,且首轮实测这条路径在 Codex 上
#   同样撞见了 /brain 查错数据源的问题——已经很扎实地证明过一次,记入 findings,
#   不在这里重复浪费一轮真钱)。M9 的判据是"同一句 /work 语义在两只手上是否一致",
#   所以这里显式点名用 /work(matching 一个已经过了冷启动、知道要用哪个命令的用户)。
budget_turn "让 Codex 去处理"
s9="$(codex_act --label M9_CODEX --cwd "$WORKDIR" --persona-id "$PERSONA" \
    --msg '/work 看看有没有等我处理的活,有就领了做掉,改动留在本地不要 push。')"
echo "$s9" > "$OUT/steps/M9_summary.json"
sleep 5
FINAL_STATUS="$(mcp recall_board "{\"view\":\"list\",\"board\":\"$PBOARD\",\"status\":\"\"}" | python3 -c "
import json,sys
try: d=json.load(sys.stdin)
except Exception: d={}
cs=[c for c in d.get('cards',[]) if c.get('id')=='$PID']
print(cs[0]['status'] if cs else 'not_found')
" 2>/dev/null)"
a "★ Codex 真的调了 MCP 工具(不是空手编)" \
  bash -c "echo '$s9' | python3 -c \"import json,sys; print(len(json.load(sys.stdin).get('tools',[])))\" 2>/dev/null | grep -qv '^0$'"
a "★ 探针卡真的被 Codex 关掉了(同一套语义在两只手上真的一致)" bash -c "[ '$FINAL_STATUS' = 'done' ]"
rec M9_CROSSHAND "$([ $FAILED -eq 0 ] && echo pass || echo fail)" "卡终态=$FINAL_STATUS(engine=codex,无 slash,读本地 spec)" "$s9"

echo "▶ 清场(探针卡若未被 Codex 正常关闭,回退用 reset_project)"
if [ "$FINAL_STATUS" != "done" ] && [ -n "$PBOARD" ]; then
  reset_project "$PBOARD" "M9 探针未被 codex 正常收尾,回退清理" || true
fi

budget_report
a "预算在声明范围内" budget_assert

printf '\n== %s: %s ==\n' "$JOURNEY" "$([ $FAILED -eq 0 ] && echo 全过 || echo 有失败)"
exit "$FAILED"

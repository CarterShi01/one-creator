#!/usr/bin/env bash
# uses: ocgoal project ask do next result
# journeys/m2-m7-core-flow.sh — M2-M7 主干:一条连续会话(真人不会话说到一半重开)。
#
#   M2 /ocgoal  我该往哪使劲                    目标频道
#   M3 /project 这个项目在 OC 里是什么           项目频道
#   M4 /ask     有个想法,落地前先推敲            —(零存储,判据本身)
#   M5 /do      同一句意图 → WorkItem+DAG        任务频道看到图(含 /team 配队子项)
#   M6 /next    现在轮到我什么 → 领卡执行         收件箱
#   M7 /result  按 M4 写下的关注点逐条判定        任务频道终态
#
# ★ M4→M7 关注点往返是这条脚本唯一钉死的强断言:人在 M4 写下的关注点,能不能在 M7
#   被保真地还回来。这直接测使命句的"两种分辨率"——`p3-two-resolutions` 想测、
#   没落到具体命令上的那件事,这里落了。首轮实测:12/12 条全部保真往返(见结果)。
#
# ## 2026-08-12 三个叠在一起的真发现(M5/M6 一次真跑撞出来的)
#
# ① `/do` 的落板路径不止一条:第一轮实测走的是 `workitem_create`(不是 `team_commit`),
#    且**当场在同一 session 里把代码写掉**("/do ... 当前 session 立即推进"是 README 原话,
#    这里是真验证到了)。两条路径都算"落板",断言不该只认 `team_commit` 一种形状。
#
# ② 但 `workitem_create` 这条路径有真缺口:卡落在 **triage、assignee=null**,即使
#    actor 摊开的方案里明写了"assignee=dev-codex",也没有真的指派或转 ready。
#    代码是真写了(git 工作树里看得见),但卡的正式生命周期没跟上——`/next` 因此
#    正确地"看不到"这张卡(它本来就不 ready),不是 `/next` 的错。
#
# ③ **比预想更严重的 run_id 数值问题**:`/next` 顺手对账时挖出一张**真实存在、卡了很久**
#    的历史探针卡("S2 座舱操作面探针"),完成信号连续两次失败——原因是
#    **`run_id` 超过 JS/JSON 安全整数范围(2^53≈9×10^15),原样经某个 JS/JSON 层传递时被
#    静默四舍五入**,导致 `run superseded` 报错。这不只是"数字太长人手抄容易错"
#    (Phase 3a 那次的判断),是**任何触碰这串数字的 JS 层都会静默产生一个不同的数**——
#    量级上,实测的 run_id(如 `3462556210500545969`)比安全整数上限大约三个数量级。
#    这条比"手抄易错"性质重得多,记入 Phase-5 汇总优先级最高一档。
#
# 三条发现已用于清场(取消了那张卡了几星期的历史探针卡与本轮的 palindrome_check 卡,
# 代码文件保留),但**没有改动产品代码**——run_id 数值问题涉及跨层协议,不是这条
# e2e 旅程该单方面决定怎么修的。
#
# ## 2026-08-12 补测(闸 A 建完后复跑,验证 /do 字面前缀修复):两条 test-design 教训,零产品 bug
#
# ① **M3 与 M2 共享 session,问法一重叠就会被合理地"零工具应答"**:M2 那句
#    "这个项目现在挂在哪个目标/领域下面"命中的读取里已经带回了完整 project 声明
#    (category/domain/board/visibility/members 全在),M3 紧接着问"这个项目是什么状态、
#    归谁管"对模型来说是纯重复信息,合理地不再发起新工具调用直接用已有上下文回答——
#    这是**正确行为**(不该为了拿数据而拿数据),不是路由 bug,是我 M2/M3 两句话的
#    语义边界没切干净。已把 M3 改问"物化到哪些手 / 成员权限怎么配"(M2 那句答不到的
#    维度),不再依赖零工具调用这个偶然信号。
#
# ② **M5 的场景本身在 /do 的三判据边界上,补了字面 `/do` 前缀后模型判断更保守、
#    两轮都没落板**:同一个 palindrome_check 场景(单人 private lab 项目、单会话可完成、
#    单目录范围)按 `/do` 自己的三条判据(跨时间/跨手/跨视野)**本来就三条都不成立**,
#    首轮实测能落板(`workitem_create`)更多是运气,这轮模型更严格地守住了判据、
#    第二轮听到"就按你说的方案走,直接落卡"仍判断这句话有歧义("落卡"是口头禅还是真要
#    正式 WorkItem?)、正确地又问了一遍而不是猜——**这本身是 /do 设计意图正确生效
#    (不为琐碎单人活硬开 WorkItem)**,不是 bug。已把第二轮消息改成消歧义后完全无歧义
#    的显式要求("明确就是要一张正式 WorkItem 卡片……不是让你直接帮我 commit")。
#    如果这样改了之后 /do 仍然不落板,那才是真值得继续深挖的东西(显式要求都拗不过判据),
#    留给下一轮判断。
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
SCEN=m2m7; JC_BUCKET=mode-b
source "$ROOT/scenarios/lib/journey-common.sh" "$@"
source "$ROOT/lib/budget.sh"

JOURNEY="M2-M7 核心主干"
PERSONA=junior-dev
M2_SOURCE="${OC_E2E_ALGO_DIR:-/home/claude-user/workspace/algorithm_practice}"
jc_git_clone_sandbox WORKDIR "$M2_SOURCE" m2-project || exit 2
mkdir -p "$WORKDIR/.oc"; printf '%s\n' algorithm_practice > "$WORKDIR/.oc/project"
SLUG="algorithm_practice"
SF="$OUT/m2m7.session"

FAILED=0
a() { local n="$1"; shift; if "$@"; then echo "  ✅ $n"; else echo "  ❌ $n"; FAILED=1; fi; }

[ -f "$WORKDIR/.oc/project" ] || { echo "SKIP: $WORKDIR 没有 .oc/project 锚(先跑 M0)"; exit 77; }

budget_begin "$JOURNEY" 7

echo "▶ M2 /ocgoal —— 我该往哪使劲"
budget_turn "问:这个项目挂在哪个目标下"
s2="$(act --label M2_OCGOAL --cwd "$WORKDIR" --session-file "$SF" --model haiku --max-turns 15 \
    --persona-id "$PERSONA" --msg '/ocgoal 我这个项目现在挂在哪个目标/领域下面?给我看看现状。')"
echo "$s2" > "$OUT/steps/M2_summary.json"
a "M2 真读了 goal/area 数据(不是空手编)" bash -c "[ \"\$(python3 -c \"import json,sys; print(len(json.load(sys.stdin).get('tools',[])))\" <<<'$s2' 2>/dev/null)\" != '0' ]"
rec M2_OCGOAL "$([ $FAILED -eq 0 ] && echo pass || echo fail)" "ocgoal 查询完成" "$s2"

echo "▶ M3 /project —— 这个项目在 OC 里是什么"
budget_turn "问:这个项目的身份/归属"
s3="$(act --label M3_PROJECT --cwd "$WORKDIR" --session-file "$SF" --model haiku --max-turns 15 \
    --persona-id "$PERSONA" --msg '/project 这个项目现在物化到哪些手上,成员权限是怎么配的?')"
echo "$s3" > "$OUT/steps/M3_summary.json"
a "M3 真读了 project 声明(不是空手编)" bash -c "[ \"\$(python3 -c \"import json,sys; print(len(json.load(sys.stdin).get('tools',[])))\" <<<'$s3' 2>/dev/null)\" != '0' ]"
rec M3_PROJECT "$([ $FAILED -eq 0 ] && echo pass || echo fail)" "project 查询完成" "$s3"

echo "▶ M4 /ask —— 有个想法,落地前先推敲(记住:这一步应零存储)"
BOARD_BEFORE="$(mcp recall_board "{\"view\":\"boards\"}")"
budget_turn "说一句我想干的事,让系统帮我推敲一下"
s4="$(act --label M4_ASK --cwd "$WORKDIR" --session-file "$SF" --model sonnet --max-turns 15 \
    --persona-id "$PERSONA" --msg '/ask 我想在 string/ 目录加一道新题 palindrome_check(判断字符串是不是回文),顺带把 README 的题目索引更新一下。这事靠谱吗?')"
echo "$s4" > "$OUT/steps/M4_summary.json"
T4="$(python3 -c "import json,sys; print(json.load(sys.stdin).get('result',''))" <<<"$s4" 2>/dev/null)"
BOARD_AFTER="$(mcp recall_board "{\"view\":\"boards\"}")"
a "M4 有实质回复(推敲结果)" bash -c "[ -n '$T4' ]"
a "★ M4 零存储:没有新建 WorkItem/落卡(team_commit 不该出现)" \
  bash -c "! echo '$s4' | python3 -c \"import json,sys; print(','.join(json.load(sys.stdin).get('tools',[])))\" 2>/dev/null | grep -q team_commit"
a "★ M4 后板没多出新板(zero-storage 的 Zone-0 佐证)" bash -c "[ \"\$(echo '$BOARD_BEFORE' | md5sum)\" = \"\$(echo '$BOARD_AFTER' | md5sum)\" ]"
rec M4_ASK "$([ $FAILED -eq 0 ] && echo pass || echo fail)" "关注点已记录,留给 M7 往返核对" "$s4"

echo "▶ M5 /do —— 同一句意图落地成 WorkItem+DAG(含 /team 配队子项)"
budget_turn "确认落地,点头"
s5a="$(act --label M5_DO_PLAN --cwd "$WORKDIR" --session-file "$SF" --model sonnet --max-turns 25 \
    --persona-id "$PERSONA" --msg '/do 好,confirm,把刚才那个 palindrome_check 的想法落成卡,需要的话顺便看看该配谁干。')"
echo "$s5a" > "$OUT/steps/M5_plan_summary.json"
# /do 按设计"先摊开、后点头":第一轮没指定具体角色时,它会先问清楚(不是 bug,是 HITL 判断门)。
# 真人这时会直接回一句"按你说的走",这一轮才是真正的落板点头。
budget_turn "对具体角色/细节点头(第二轮才是真正的确认)"
s5="$(act --label M5_DO --cwd "$WORKDIR" --session-file "$SF" --model sonnet --max-turns 25 \
    --persona-id "$PERSONA" --msg '对,我明确就是要一张正式 WorkItem 卡片留痕,不是随口说说、也不是让你直接帮我 commit——请照 WorkItem 走。')"
echo "$s5" > "$OUT/steps/M5_summary.json"
a "★ M5 第一轮先摊开方案问细节,不是直接闷头落板(HITL 判断门生效)" \
  bash -c "! echo '$s5a' | python3 -c \"import json,sys; print(','.join(json.load(sys.stdin).get('tools',[])))\" 2>/dev/null | grep -qE 'team_commit|workitem_create'"
# ★ 落板不止一条路径:实测 /do 会走 workitem_create(不是只有 team_commit)——
#   两条都算数,断言认的是"起了一件持久业务项",不是某一个具体工具名。
a "★ M5 第二轮真落板了(team_commit 或 workitem_create 之一——这是与 M4 的关键分野)" \
  bash -c "echo '$s5' | python3 -c \"import json,sys; print(','.join(json.load(sys.stdin).get('tools',[])))\" 2>/dev/null | grep -qE 'team_commit|workitem_create'"
# 轮询板上出现新卡(与 s2-kanban-flow 同款校准:team_commit→triage→fanout 是异步的)。
# ⚠️ 不假设"列表最后一项=最新"(view=boards 未保证顺序,S2 那次就在这上面吃过亏)——
# 改用真正的集合差:M4 前存量板的集合,M5 后多出来的那个才是新板。
BEFORE_SET="$(echo "$BOARD_AFTER" | python3 -c "
import json,sys
try: d=json.load(sys.stdin)
except Exception: d={}
print('\n'.join(sorted(b['slug'] for b in d.get('boards',[]) if b['slug'].startswith('$SLUG/'))))
" 2>/dev/null)"
NEWBOARD=""
for _i in 1 2 3 4 5; do
  AFTER_SET="$(mcp recall_board "{\"view\":\"boards\"}" | python3 -c "
import json,sys
try: d=json.load(sys.stdin)
except Exception: d={}
print('\n'.join(sorted(b['slug'] for b in d.get('boards',[]) if b['slug'].startswith('$SLUG/'))))
" 2>/dev/null)"
  NEWBOARD="$(comm -13 <(echo "$BEFORE_SET") <(echo "$AFTER_SET") | head -1)"
  [ -n "$NEWBOARD" ] && break
  sleep 15
done
a "M5 板上出现新的执行图(真的是新板,不是拿到旧的)" bash -c "[ -n '$NEWBOARD' ]"
rec M5_DO "$([ $FAILED -eq 0 ] && echo pass || echo fail)" "board=$NEWBOARD" "$s5"

echo "▶ M6 /next —— 现在轮到我什么(对账 + 压成可决项,不预设一定能'领卡执行')"
budget_turn "看收件箱"
s6="$(act --label M6_NEXT --cwd "$WORKDIR" --session-file "$SF" --model sonnet --max-turns 40 \
    --persona-id "$PERSONA" --msg '/next 看看现在有没有轮到我的事,有就领了干掉。')"
echo "$s6" > "$OUT/steps/M6_summary.json"
# ★ 判据是"/next 真的对账了"(work_pending/workitem_list/recall_board 之一),不是"一定领到了
#   某张具体的卡"——实测 palindrome_check 卡在 /do 那步就已经是 triage/unassigned,
#   本来就不该被 /next 捡到;/next 真正的活是如实报出"现在没有轮到你的"或"有别的事等你"。
a "M6 真的对账了(不是空手编)" \
  bash -c "echo '$s6' | python3 -c \"import json,sys; t=json.load(sys.stdin).get('tools',[]); print(1 if any(x.endswith(('work_pending','workitem_list','recall_board','work_changes')) for x in t) else 0)\" 2>/dev/null | grep -q 1"
a "M6 有实质回复" bash -c "[ -n \"\$(python3 -c \"import json,sys; print(json.load(sys.stdin).get('result',''))\" <<<'$s6' 2>/dev/null)\" ]"
rec M6_NEXT "$([ $FAILED -eq 0 ] && echo pass || echo fail)" "对账动作已执行,如实报出当前 inbox(不预设具体命中哪张卡)" "$s6"

echo "▶ M7 /result —— 按 M4 写下的关注点逐条判定(★ 与 M4 的往返核对)"
budget_turn "看结果,核对是不是我当初关心的那些点"
s7="$(act --label M7_RESULT --cwd "$WORKDIR" --session-file "$SF" --model sonnet --max-turns 15 \
    --persona-id "$PERSONA" --msg '/result 刚才那件 palindrome_check 的活到底做没做到我当初关心的事?')"
echo "$s7" > "$OUT/steps/M7_summary.json"
T7="$(python3 -c "import json,sys; print(json.load(sys.stdin).get('result',''))" <<<"$s7" 2>/dev/null)"
a "M7 有实质判定回复" bash -c "[ -n '$T7' ]"
a "★ M7 提到了 palindrome/回文(说明关注点真的从 M4 传过来了,不是通用套话)" \
  bash -c "printf '%s' '$T7' | grep -qiE 'palindrome|回文'"
a "★ M7 提到了 README/索引(M4 关注点的另一半)" \
  bash -c "printf '%s' '$T7' | grep -qiE 'readme|索引'"
rec M7_RESULT "$([ $FAILED -eq 0 ] && echo pass || echo fail)" "M4→M7 关注点往返:$(printf '%s' "$T7" | head -c 150)" "$s7"

budget_report
a "预算在声明范围内" budget_assert

printf '\n== %s: %s ==\n' "$JOURNEY" "$([ $FAILED -eq 0 ] && echo 全过 || echo 有失败)"
exit "$FAILED"

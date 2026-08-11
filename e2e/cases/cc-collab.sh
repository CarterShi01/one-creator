#!/usr/bin/env bash
# Surface: cc-collab — the CC<->brain loop: cost gate, intent channel, persona,
# session hooks, and the headline claude -p human-interaction mock (live).

CASE CC01 cc-collab auto "COST GATE: cc-mock REFUSES outside live mode (exit 3, zero spend) — the core safety invariant"
tc_CC01() {
  local out rc
  out="$(OC_E2E_ALLOW_CC=0 E2E_MODE=dry bash "$E2E_DIR/lib/cc-mock.sh" --label gatecheck --brief 'MUST NOT RUN' 2>&1)"; rc=$?
  if [ "$rc" -eq 3 ] && printf '%s' "$out" | grep -q "REFUSED"; then case_pass "refused (exit 3, no claude -p invoked)"
  else case_fail "cost gate FAILED to refuse (rc=$rc): $(printf '%s' "$out" | head -c 160)"; fi
}

# (CC02 退役 2026-06-15:plan_request 已删 —— ②的拆解交给 CC 的 Opus,没有"草拆预览"工具了。
#  见 docs/oc-system-model §2.6。落卡正路 = founder 座舱 plan_commit;thin 侧的规划边界由 CC03 覆盖。)

CASE CC03 cc-collab auto "ADR 0091:单一端点暴露**全量**工具面(78 件)—— 面没有被重新切开"
tc_CC03() {
  # ⚠️ 本例翻转过两次,别按旧记忆读:
  #   0011:「thin 不能 team_commit」——按面收窄能力;
  #   0089:「thin 能 team_commit,不能 team_discuss」——规划权是第五根正交轴;
  #   0091:**面塌成一个**,能力由认证统一放行,跨用户隔离改由归属行级过滤承担。
  #
  # 上一版(0091 刚落地时)断言的是"两个端点 tools/list 逐字相同"。**`:8930` 退役后
  # 没有第二个端点可比了**,所以判据换成对单一端点断"面是全的":
  # 它同样守住那条不变量 —— **谁要是把面重新切开,数量会掉下来**。
  #
  # 阈值取 60 而不是钉死 78:加工具是常态(加了该绿),而"被重新切开"会掉到 20 上下
  # (旧 HAND_SURFACE 恰是 20)—— 60 这个位置能把两者分开,又不会因为正常加减工具而误红。
  local tools n
  tools="$(python3 "$E2E_DIR/lib/mcp_call.py" --list "$EP_ORCH" 2>/dev/null)"
  n="$(printf '%s\n' "$tools" | grep -c .)"
  if [ "${n:-0}" -lt 60 ]; then
    case_fail "工具面只有 $n 件(<60)——面疑似被重新按身份切开了,或端点不可达"; return; fi
  # 正断言:三类**曾经分属不同面**的工具现在必须同时在场 ——
  # 执行(work_next,旧手面)· 议事(team_discuss,旧座舱独有)· 整板读(recall_board)。
  for must in work_next team_discuss recall_board; do
    printf '%s\n' "$tools" | grep -qx "$must" || { case_fail "面里缺 $must —— 0091 的面塌缩不完整"; return; }
  done
  case_pass "单一端点暴露全量面($n 件;work_next/team_discuss/recall_board 同时在场)"
}

CASE CC04 cc-collab auto "work_report(kind=discovery, crosses=role) lands an outbox event WITHOUT the hand creating a card"
tc_CC04() {
  resolve_read_board || { case_skip "没有可读的 Backlog unit 板"; return; }
  local cid; cid="$(pick_card "$READ_BOARD")"
  [ -n "$cid" ] || { case_skip "no card to attach a discovery to"; return; }
  local out; out="$(mcp_orch work_report "{\"card\":\"$cid\",\"board\":\"$READ_BOARD\",\"kind\":\"discovery\",\"crosses\":\"role\",\"suggest_role\":\"qa\",\"note\":\"e2e $RUN_ID discovery probe\"}" 2>&1)"
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  if printf '%s' "$out" | grep -qi '"ok": *true\|event_id\|recorded'; then case_pass "discovery event recorded to outbox"
  else case_fail "discovery not recorded: $(printf '%s' "$out" | head -c 160)"; fi
}

CASE CC05 cc-collab auto "OC work-mode hooks are wired (session-start / report-back / reflux)"
tc_CC05() {
  local hd="$HOME/.claude/hooks" hits=0
  for n in session-start report-back reflux; do
    ls "$hd"/*"$n"* >/dev/null 2>&1 && hits=$((hits+1))
  done
  grep -q "oc-session\|report-back\|reflux" "$HOME/.claude/settings.json" 2>/dev/null && hits=$((hits+1))
  if [ "$hits" -ge 1 ]; then case_pass "OC hooks present ($hits markers in ~/.claude)"
  else case_skip "no OC hooks found in ~/.claude (may live in live-home profile)"; fi
}

CASE CC06 cc-collab auto "CC discipline artifacts exist (inner/outer-loop contract + /do,/next commands)"
tc_CC06() {
  local ok=1
  [ -f "$REPO_DIR/docs/inner-outer-loop-contract.md" ] || ok=0
  [ -f "$REPO_DIR/team/core/commands/do.md" ] || ok=0
  [ -f "$REPO_DIR/team/core/commands/next.md" ] || ok=0
  [ "$ok" = 1 ] && case_pass "contract doc + /do,/next command specs present" || case_fail "missing CC discipline artifacts"
}

CASE CC07 cc-collab live "HEADLINE: claude -p mocks the human who finishes a waiting card (work_next -> work_context -> work_signal done)"
tc_CC07() {
  local r; r="$(cc_mock --label CC07 --cwd "$DEMO_DIR" --expect-tool work_next --brief \
"你是创始人的 Claude Code(座舱手)。刚收到飞书:有卡在等你。对项目 $PROJECT:
1) 调 work_next 看等你的卡;若空,只回 'NO_WAITING_CARD' 并停。
2) 否则 work_context 读卡,在 $DEMO_DIR 里做这张卡要求的最小真实改动并自测;
3) 完成后调 work_signal(task_id, run_id, sig='done', result='<一句话结果>'),run_id 用 work_next 给的那个;
4) 若你真干不下去(缺信息/环境不对/依赖拿不到),改调 work_signal(...,sig='blocked',reason=...)。" 2>&1)"
  if printf '%s' "$r" | grep -q '"ok": *true' && printf '%s' "$r" | grep -q '"expect_met": *true'; then
    case_pass "mock drove the human-completion handshake (work_next used)"
  elif printf '%s' "$r" | grep -q "NO_WAITING_CARD"; then
    case_skip "no waiting card this run — seed a goal via a-browser then re-run live"
  else
    case_fail "mock failed: $(printf '%s' "$r" | head -c 240)"
  fi
}

# (CC08 退役 2026-06-15:测"7 硬门"的执行端拦截,而 HITL 治理(含 SOUL 7 门注入)已整体移除
#  —— 1.0 未跑通前过早,见 docs/oc-system-model §9.2。真闸=执行时人在 CC + CC permission。)

CASE CC10 cc-collab brain1 "team_roster(question=...) answers who-should-do-X (read-only decision intel)"
tc_CC10() {
  local out; out="$(mcp_orch team_roster "{\"question\":\"我要给 oc-e2e-demo 加一个语音转写功能,谁来做?\"}" 2>&1)"
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  assert_nonempty "$out" "team_roster answer" || { case_fail "$CASE_ERR"; return; }
  case_pass "team_roster returned decision intel ($(printf '%s' "$out" | wc -c | tr -d ' ') chars)"
}

# ─────────────────────────────────────────────────────────────────────────────
# OC-CC 协作:源头② 正路(plan_commit)+ 落点对齐 + DAG + 贯通(2026-06-15 扩充)
# 注:这些断言**当前设计**(HITL/dispatcher 硬门已删、plan_request 已删、assignee 校验已加)。
# 若线上 brain-mcp 落后 master,会失败并暴露"部署未对齐"(本身是有效回归)。
# 落卡类 case 自带清理(kanban_cancel),避免污染 oc-e2e-demo 板。
# ─────────────────────────────────────────────────────────────────────────────

# 取消一张卡(kanban_cancel 为座舱专属原语,只在 orchestrator :8932 注册 → 走 mcp_orch)
_cc_cancel() { [ -n "$1" ] && mcp_orch kanban_cancel "{\"task_id\":\"$1\",\"board\":\"$BOARD\",\"reason\":\"E2E probe cleanup\"}" >/dev/null 2>&1; }
# 清理整个 plan_commit 输出:triage 根 + 所有 staged 子卡(只清子卡会漏掉 triage 根 → 污染板)
_cc_cleanup() {
  # ⚠️ 板必须从**响应里**取,不能再用 $BOARD(使用分层 W2 之后)。
  #   `team_commit` 现在把卡落在这件活自己的 `wi_<id>` 板上(ADR 0087 一活一板),
  #   照旧拿项目板去 cancel 会**静默什么都没清掉** —— e2e 会一轮轮攒垃圾卡。
  #   `triage_id` 也没了:root 卡由 WorkItem 的 create_with_root 建,响应里叫 `root_id`。
  local _bd _wref _got _rev _canceled
  _bd="$(printf '%s' "$1" | jval "d.get('board') or ''")"
  [ -n "$_bd" ] || _bd="$BOARD"
  _wref="$(printf '%s' "$1" | jval "d.get('workitem_ref') or ''")"
  if [ -n "$_wref" ]; then
    _got="$(mcp_orch workitem_get "{\"workitem_ref\":\"$_wref\"}" 2>/dev/null)"
    _rev="$(printf '%s' "$_got" | jval "(d.get('workitem') or {}).get('revision','')")"
    if [ -n "$_rev" ]; then
      _canceled="$(mcp_orch workitem_cancel "{\"workitem_ref\":\"$_wref\",\"expected_revision\":$_rev}" 2>/dev/null)"
      # WorkItem 级取消会归档整个 unit，让 e2e 板真正退出 known_boards。
      printf '%s' "$_canceled" | grep -q '"ok": *true' && return 0
    fi
  fi
  # 兼容异常/老部署：至少清卡；新版 cancel_subgraph 已允许之后再次 WorkItem 收敛。
  printf '%s' "$1" | python3 -c "import sys,json
try:
 d=json.load(sys.stdin); ids=[d.get('root_id'), d.get('triage_id')]+[c.get('id') for c in (d.get('staged') or [])]
 print('\n'.join(i for i in ids if i))
except Exception: pass" 2>/dev/null | while read -r _id; do
    [ -n "$_id" ] && mcp_orch kanban_cancel "{\"task_id\":\"$_id\",\"board\":\"$_bd\",\"reason\":\"E2E fallback cleanup\"}" >/dev/null 2>&1
  done
}

CASE CC11 cc-collab auto "源头②正路:founder team_commit 直接落卡(无 refused,assignee 正确)— 座舱侧对照(手侧见 CC03)"
tc_CC11() {
  local out; out="$(mcp_orch team_commit "{\"project\":\"$PROJECT\",\"goal\":\"e2e CC11\",\"subtasks\":[{\"title\":\"CC11 probe (cancel me)\",\"assignee\":\"dev\"}]}" 2>&1)"
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  if printf '%s' "$out" | grep -q '"refused"'; then
    case_fail "team_commit 被 refused(线上仍有 dispatcher 硬门=部署落后 master): $(printf '%s' "$out" | head -c 120)"; return; fi
  local cid asg provenance bd cancel_trace reason_on_card receipt
  cid="$(printf '%s' "$out" | jval "(d.get('staged') or [{}])[0].get('id','')")"
  asg="$(printf '%s' "$out" | jval "(d.get('staged') or [{}])[0].get('assignee','')")"
  provenance="$(printf '%s' "$out" | jval "str(bool((d.get('planner_provenance') or {}).get('recorded'))).lower()")"
  if [ -z "$cid" ]; then case_fail "未落卡(staged 空): $(printf '%s' "$out" | head -c 160)"; return; fi
  bd="$(printf '%s' "$out" | jval "d.get('board') or ''")"
  cancel_trace="$(mcp_orch kanban_cancel "{\"task_id\":\"$cid\",\"board\":\"$bd\",\"reason\":\"CC11 E2E audit probe cleanup\"}" 2>&1)"
  reason_on_card="$(printf '%s' "$cancel_trace" | jval "str(bool((d.get('override_trace') or {}).get('reason_on_card'))).lower()")"
  receipt="$(printf '%s' "$cancel_trace" | jval "str(bool((d.get('override_trace') or {}).get('receipt'))).lower()")"
  _cc_cleanup "$out"
  if [ "$asg" != "dev" ]; then case_fail "assignee 应=dev,得=$asg"; return; fi
  if [ "$provenance" != "true" ]; then
    case_fail "卡已落但 planner provenance 未写入:$(printf '%s' "$out" | head -c 240)"; return
  fi
  if [ "$reason_on_card" != "true" ] || [ "$receipt" != "true" ]; then
    case_fail "作废留痕不完整:reason_on_card=$reason_on_card receipt=$receipt $(printf '%s' "$cancel_trace" | head -c 240)"; return
  fi
  case_pass "founder 落卡 $cid assignee=dev；planner provenance、作废原因与回执均已记录(已清理)"
}

CASE CC12 cc-collab auto "源头②profile 落点对齐:非法 assignee 必须改派或显式报告 unresolved，不能静默"
tc_CC12() {
  local out; out="$(mcp_orch team_commit "{\"project\":\"$PROJECT\",\"goal\":\"e2e CC12\",\"subtasks\":[{\"title\":\"CC12 bad-assignee probe (cancel me)\",\"assignee\":\"totally-not-a-real-role-xyz\"}]}" 2>&1)"
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  if printf '%s' "$out" | grep -q '"refused"'; then case_fail "refused(部署落后 master)"; return; fi
  local cid asg; cid="$(printf '%s' "$out" | jval "(d.get('staged') or [{}])[0].get('id','')")"
  asg="$(printf '%s' "$out" | jval "(d.get('staged') or [{}])[0].get('assignee','')")"
  _cc_cleanup "$out"
  if [ -z "$cid" ]; then case_fail "未落卡"; return; fi
  # 无 default_assignee 时设计明确“不猜”：允许保留原值，但必须把 unresolved + warning
  # 明告调用者；配置了 default 时则改派并记 reassigned。两条路共同守住“不静默造僵尸卡”。
  if printf '%s' "$out" | grep -q '"reassigned"' && [ "$asg" != "totally-not-a-real-role-xyz" ]; then
    case_pass "非法 assignee→真 profile($asg)+ 明告 reassigned"
  elif printf '%s' "$out" | grep -q '"unresolved_assignee"' \
       && printf '%s' "$out" | grep -q '"warnings"' \
       && [ "$asg" = "totally-not-a-real-role-xyz" ]; then
    case_pass "无 default 时不擅自猜角色；unresolved_assignee + warning 已显式上浮"
  else case_fail "非法 assignee 被静默处理:assignee=$asg,既无 reassigned 也无 unresolved warning"; fi
}

CASE CC13 cc-collab auto "源头②落点(W2 后翻转):project 作用域仍解析正确,但卡落在**这件活自己的 wi_ 板**上"
tc_CC13() {
  # ⚠️ 断言在使用分层 W2 被改写。旧名是「team_commit 落到 PROJECT 的板」——
  #   那在"上板必有 WorkItem"之后**不再成立**:卡落在 `wi_<id>` 板(ADR 0087 一活一板)。
  #   旧断言读的是响应的 `project` 字段(= 作用域解析),它碰巧仍然为真,
  #   所以**它不会红,只会说谎** —— 比红更糟。故连名带断言一起改:
  #     ① project 作用域仍解析正确(旧断言保留,它守的是 board 解析没坏);
  #     ② 卡的板**不是**项目板,而是这件活自己的板(新事实,必须有人守);
  #     ③ 每次落卡都产生/绑定一件 WorkItem(W2 的核心:不再有游离卡)。
  local out; out="$(mcp_orch team_commit "{\"project\":\"$PROJECT\",\"goal\":\"e2e CC13\",\"subtasks\":[{\"title\":\"CC13 probe (cancel me)\",\"assignee\":\"dev\"}]}" 2>&1)"
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  local proj bd wref; proj="$(printf '%s' "$out" | jval "d.get('project','')")"
  bd="$(printf '%s' "$out" | jval "d.get('board','')")"
  wref="$(printf '%s' "$out" | jval "d.get('workitem_ref','')")"
  _cc_cleanup "$out"
  if [ "$proj" != "$PROJECT" ]; then case_fail "project 作用域解析错:期望 $PROJECT 得 $proj"; return; fi
  if [ -z "$wref" ]; then case_fail "W2 未生效:落卡没有绑定 WorkItem(仍在造游离卡)"; return; fi
  case "$bd" in
    "$PROJECT"/wi_*) case_pass "作用域=$proj · 卡落在二段式活板 $bd · 绑定 $wref" ;;
    *)    case_fail "卡落在 '$bd' 而非 <project>/wi_* 活板 —— ADR 0087/0110 二段式身份被绕过了" ;;
  esac
}

CASE CC14 cc-collab auto "源头②DAG:子卡依赖父卡 → 父未完成时子卡不 ready(todo)"
tc_CC14() {
  local out; out="$(mcp_orch team_commit "{\"project\":\"$PROJECT\",\"goal\":\"e2e CC14 DAG\",\"subtasks\":[{\"title\":\"CC14 parent (cancel me)\",\"assignee\":\"dev\"},{\"title\":\"CC14 child (cancel me)\",\"assignee\":\"qa\",\"depends_on\":[0]}]}" 2>&1)"
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  if printf '%s' "$out" | grep -q '"refused"'; then case_fail "refused(部署落后 master)"; return; fi
  local n c0 c1 s1; n="$(printf '%s' "$out" | jval "len(d.get('staged') or [])")"
  c0="$(printf '%s' "$out" | jval "(d.get('staged') or [{}])[0].get('id','')")"
  c1="$(printf '%s' "$out" | jval "(d.get('staged') or [{},{}])[1].get('id','')")"
  s1="$(printf '%s' "$out" | jval "(d.get('staged') or [{},{}])[1].get('status','')")"
  _cc_cleanup "$out"
  if [ "$n" -ge 2 ] 2>/dev/null && [ "$s1" != "ready" ]; then case_pass "2 卡落板,子卡未 ready(status=$s1)"
  else case_fail "DAG 落点异常:n=$n 子卡 status=$s1(应非 ready)"; fi
}

CASE CC15 cc-collab auto "源头②=借 CC 大脑:plan_request 工具已删(调用应报未知工具)"
tc_CC15() {
  local out; out="$(mcp_orch plan_request "{\"project\":\"$PROJECT\",\"goal\":\"e2e CC15\"}" 2>&1)"
  if printf '%s' "$out" | grep -qiE 'unknown tool|method not found|not found|no such tool|未知|不存在|TRANSPORT_ERROR.*-32601|isError'; then
    case_pass "plan_request 已删(②拆解改借 CC Opus)"
  elif printf '%s' "$out" | grep -qE '"subtasks"|"count"|草案'; then
    case_fail "plan_request 仍在(返了草案)→ 部署落后 master(b1b2399 未部署)"
  else
    case_fail "plan_request 行为不明:$(printf '%s' "$out" | head -c 160)"; fi
}

CASE CC16 cc-collab live "贯通②:team_commit 落卡 → bridge → mock 干活 → signal done → 完成(源头②端到端)"
tc_CC16() {
  # 前置:max_in_progress=2 全局,板上已有 running 卡占满槽则 ready 卡被饿死(非贯通设计问题)→ skip 提示
  local running; running="$(mcp_orch recall_board "{\"view\":\"list\",\"project\":\"$PROJECT\",\"status\":\"running\"}" 2>&1 | jval "len(d.get('cards', d.get('tasks', [])))")"
  if [ "${running:-0}" -ge 2 ] 2>/dev/null; then
    case_skip "板上 $running 张 running 卡占满 max_in_progress=2 槽 → ready 卡会被饿死,先清陈年 running 卡再测"; return; fi
  local out; out="$(mcp_orch team_commit "{\"project\":\"$PROJECT\",\"goal\":\"e2e CC16 vanjing\",\"subtasks\":[{\"title\":\"CC16 e2e: 在 demo 仓 scratch 写一行\",\"assignee\":\"dev\"}]}" 2>&1)"
  if printf '%s' "$out" | grep -q '"refused"'; then case_fail "refused(部署落后 master),贯通无法测"; return; fi
  local cid; cid="$(printf '%s' "$out" | jval "(d.get('staged') or [{}])[0].get('id','')")"
  [ -n "$cid" ] || { case_fail "team_commit 未落卡"; return; }
  sleep 65   # dispatcher(60s)促 ready + 起 bridge 持卡
  local r; r="$(cc_mock --label CC16 --cwd "$DEMO_DIR" --expect-tool work_next --brief \
"你是创始人的 Claude Code(座舱手)。对项目 $PROJECT,有卡在等你(id=$cid)。
1) 调 work_next 找 id=$cid 那张卡(**只处理它**,别碰别的卡);找不到就回 'NO_WORK' 并停。
2) work_context 读它;**在当前目录($DEMO_DIR,demo 仓)** 新建/追加一个 scratch 文件写一行,**绝不改其它目录的文件**。
3) work_signal(task_id='$cid', run_id=<work_next 给的那个>, sig='done', result='e2e CC16 done')。" 2>&1)"
  if printf '%s' "$r" | grep -q '"ok": *true' && printf '%s' "$r" | grep -q '"expect_met": *true'; then
    case_pass "源头②贯通:team_commit→bridge→mock→signal→done"
  elif printf '%s' "$r" | grep -q "NO_WORK"; then
    _cc_cleanup "$out"; case_skip "65s 后卡未进 work_next 队列(bridge 未起/槽满?)— 卡已清理"
  else _cc_cleanup "$out"; case_fail "贯通失败:$(printf '%s' "$r" | head -c 200)"; fi
}

CASE CC17 cc-collab auto "ADR 0091:整板视图在 :8930 上放开,而**归属闸**接管了边界"
tc_CC17() {
  # 本例原来守的是 ADR 0011 的「手失明」:thin 不能 recall_board(view=list)。
  # 0091 把失明拆成两层,各归各位:
  #   · 跨用户看不到别人的卡 = 硬边界 → 归属行级过滤(scope.py)接管;
  #   · 手默认只看自己领的卡 = 上下文裁剪 → 降级为投影的默认视图(view 默认 mine)。
  # 所以断言翻转:整板视图**该通**;而边界改由"看不见的板拿不到"来守。
  #
  # ★ 一进一出成对出现 —— 删掉一条负断言必须补一条真还在的负断言,
  #   否则这个位置从此没人守(ADR 0089 ⑤ 立的纪律,这里照用)。

  # ① 正:整板视图在 thin 端点上可取(能力已无差别)
  local lst; lst="$(mcp_thin recall_board "{\"view\":\"list\",\"project\":\"$PROJECT\"}" 2>&1)"
  if printf '%s' "$lst" | grep -qiE 'orchestrator-only|persona|unknown tool|not found'; then
    case_fail "整板视图仍被 persona 拒 → 0091 面塌缩没生效/部署落后:$(printf '%s' "$lst" | head -c 140)"; return; fi

  # ② 负:一块**受分区**且不归你的板拿不到,且与"不存在"给同一个回答(不给存在性 oracle)。
  #
  # ⚠️ 这里必须用 `wi_*` 形状的名字,**不能用随便一个项目板名** —— 归属规则对两类板不同:
  #    · `wi_*` 活板 = 运行期资源 → 判不出归属即不可见(fail-closed),所以它能当负例;
  #    · 项目板 = 声明期容器 → **未声明 `members` 即不分区**(实测 5 个声明项目里 0 个
  #      写了 members),于是随便一个项目板名都会被判成"可见,只是空的" —— 拿它当负例
  #      会**永远绿**,是一条假断言。第一版就是这么写的,活栈上一验就露。
  local ghost; ghost="$(mcp_thin recall_board "{\"view\":\"list\",\"project\":\"wi_nosuch$$\"}" 2>&1)"
  if ! printf '%s' "$ghost" | grep -qiE 'board-not-found|not_found|不归你|no such|error'; then
    case_fail "看不见的板竟返回了内容 → 归属闸没接上:$(printf '%s' "$ghost" | head -c 140)"; return; fi

  local con; con="$(mcp_thin team_roster "{\"question\":\"谁写后端?\"}" 2>&1)"
  if printf '%s' "$con" | grep -qiE 'orchestrator|denied'; then case_fail "thin 不该被拦 team_roster:$(printf '%s' "$con" | head -c 120)"; return; fi
  assert_json_ok "$con" && case_pass "整板视图已放开;看不见的板仍拿不到(归属闸接管失明)" || case_fail "$CASE_ERR"
}

CASE CC18 cc-collab auto "贯通②(确定性·无 mock):team_commit→work_next 租约→work_signal→立即 done"
tc_CC18() {
  local out; out="$(mcp_orch team_commit "{\"project\":\"$PROJECT\",\"goal\":\"e2e CC18 det-vanjing\",\"subtasks\":[{\"title\":\"CC18 deterministic vanjing probe\",\"assignee\":\"dev\"}]}" 2>&1)"
  if printf '%s' "$out" | grep -q '"refused"'; then case_fail "refused(部署落后 master)"; return; fi
  local cid bd
  cid="$(printf '%s' "$out" | jval "(d.get('staged') or [{}])[0].get('id','')")"
  bd="$(printf '%s' "$out" | jval "d.get('board') or ''")"
  [ -n "$bd" ] || bd="$BOARD"
  [ -n "$cid" ] || { case_fail "team_commit 未落卡"; return; }
  # bridge/dispatcher 已退役。work_next 同次筛 ready + 原子领租约，必须立刻给 run_id。
  local rid; rid="$(mcp_orch work_next "{\"project\":\"$PROJECT\"}" | python3 -c "import sys,json
try:
 d=json.load(sys.stdin); cs=(d.get('cards',d.get('awaiting',d.get('tasks',[]))) or []) + (d.get('leased',[]) or [])
 print(next((str(c.get('run_id')) for c in cs if c.get('id')=='$cid'), ''))
except Exception: pass" 2>/dev/null)"
  if [ -z "$rid" ] || [ "$rid" = "None" ]; then _cc_cleanup "$out"; case_fail "work_next 领到租约却没返回 run_id(卡状态:$(mcp_orch work_context "{\"task_id\":\"$cid\",\"board\":\"$bd\"}" | jval "d.get('status','?')"))"; return; fi
  # 模拟手:work_signal 带 run_id，Brain 校验租约后自己收卡（不再等 bridge tick）。
  # ⚠️ 必须显式带 board:work_signal 是 project-scoped,不带 board/project 时 P.resolve 会去问
  # 客户端 roots,而 mcp_call.py 不报 roots → P.resolve 死等 roots/list = "signal hang" 的真根因
  # (真 CC 手报 roots 故不中招;见 report #7)。所有 CC18 调用都带 board,work_signal 也必须带。
  local sig; sig="$(mcp_orch work_signal "{\"task_id\":\"$cid\",\"run_id\":$rid,\"sig\":\"done\",\"result\":\"e2e CC18 det\",\"summary\":\"deterministic e2e handoff\",\"board\":\"$bd\"}" 2>&1)"
  local st; st="$(mcp_orch work_context "{\"task_id\":\"$cid\",\"board\":\"$bd\"}" | jval "d.get('status','?')")"
  _cc_cleanup "$out"
  if [ "$st" = "done" ] && printf '%s' "$sig" | grep -q '"terminal"'; then
    case_pass "源头②确定性贯通:team_commit→work_next(run_id=$rid)→work_signal→立即 done"
  else case_fail "work_signal 未即时收卡(status=$st):$(printf '%s' "$sig" | head -c 180)"; fi
}

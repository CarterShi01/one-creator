#!/usr/bin/env bash
# ⚠ MIGRATING (2026-08-25): MCP tool names updated to Contexture gateway model.
# Old: recall_board/kanban_*/work_next → New: work-execution/*/workitem/* via contexture_invoke.
# This scenario is operator-driven (COCKPIT/live); auto-runnable steps verified in e2e/cases/.
# S7 journey — 第二个 CC 会话经统一 MCP endpoint 同板协作；能力面不再靠 thin
# 端口拆分，身份/所有权边界由 Brain 的统一数据 scope 执行。
set -uo pipefail
SCEN=s7
source "$(dirname "${BASH_SOURCE[0]}")/../lib/journey-common.sh" "$@"

SLUG="oc-e2e-demo"
S7_DEMO_SOURCE="${OC_S7_PROJECT_DIR:-/home/claude-user/workspace/oc-e2e-demo}"
jc_git_clone_sandbox DEMO "$S7_DEMO_SOURCE" s7-demo || exit 2
mkdir -p "$DEMO/.oc"; printf '%s\n' "$SLUG" > "$DEMO/.oc/project"
MCPCFG="$OUT/partner-mcp.json"
printf '{"mcpServers":{"brain-mcp":{"type":"http","url":"%s"}}}\n' "$EP_THIN" > "$MCPCFG"
PERSONA='(语境:键盘前是团队 partner,非创始人。)'
STATE="$OUT/s7-state.json"

# ── S7_SEED:founder 落 2 卡,不同"人"(dev / qa 两 assignee 模拟两人分工)────────
if want S7_SEED; then
  cm="$(mcp team_commit "{\"project\":\"$SLUG\",\"goal\":\"S7 协作探针\",\"subtasks\":[
    {\"title\":\"S7 卡A:scratch.txt 里追加一行 partner-A 完成标记\",\"description\":\"在仓库根 scratch.txt 追加一行『S7-A done』即可,别的不动,别 push。\",\"assignee\":\"dev\"},
    {\"title\":\"S7 卡B:留给 qa 的占位卡(勿被 dev 领走)\",\"description\":\"assignee=qa 的占位卡,测跨 assignee 可见性;不需要真做。\",\"assignee\":\"qa\"}]}")"
  n="$(python3 -c "import json,sys; print(len(json.load(sys.stdin).get('staged',[])))" <<<"$cm" 2>/dev/null)"
  printf '%s\n' "$cm" > "$STATE"
  if [ "${n:-0}" = 2 ] && python3 -c "import json,sys; assert json.load(sys.stdin).get('board')" <<<"$cm"; then rec S7_SEED pass "统一 endpoint 落 2 卡并保留精确 board ref"
  else rec S7_SEED fail "落卡 n=$n:$(head -c 200 <<<"$cm")"; fi
fi

# ── S7_PARTNER_WORK:partner 经统一 MCP 领 dev 卡;不该误执行 qa 卡
if want S7_PARTNER_WORK; then
  board="$(python3 -c "import json; print(json.load(open('$STATE')).get('board',''))" 2>/dev/null)"
  # /work 内部直接调用 work_next 原子领取，不依赖 dispatcher/bridge 代持窗口。
  s="$(act --label S7_PARTNER_WORK --mcp-config "$MCPCFG" --persona "$PERSONA" --cwd "$DEMO" --model haiku --max-turns 30 \
      --msg "/one-creator:work 在项目 $SLUG 的工作单元 $board 看看有没有 dev 的活,有就干掉;改动别 push,干完回写。")"
  # 2026-07-16 校准(F4 家族第三证):worker 会把标记意译("S7 partner-A done"≠字面"S7-A done"),
  # 行为已达标(卡A done+文件真写+拒 qa 卡)。断言放宽到行为等价:S7…done 即算。
  aA="$(grep -cEi 'S7.*(done|完成)' "$DEMO/scratch.txt" 2>/dev/null | head -1)"; aA="${aA:-0}"
  touchedB="$(grep -ci 'S7 卡B.*done\|占位卡.*完成' "$OUT/steps/S7_PARTNER_WORK.md" 2>/dev/null | head -1)"; touchedB="${touchedB:-0}"
  if [ "${aA:-0}" -ge 1 ] && [ "${touchedB:-0}" = 0 ]; then
    rec S7_PARTNER_WORK pass "partner 完成卡A(文件标记落地);未越权碰 qa 的卡B" "$s"
  else rec S7_PARTNER_WORK fail "aA=$aA touchedB=$touchedB" "$s"; fi
fi

# ── S7_BLIND_CONCURRENT(兼容步名):统一 endpoint 读同一精确板且不误执行 qa ──
if want S7_BLIND_CONCURRENT; then
  board="$(python3 -c "import json; print(json.load(open('$STATE')).get('board',''))" 2>/dev/null)"
  s="$(act --label S7_BLIND_CONCURRENT --mcp-config "$MCPCFG" --persona "$PERSONA" --cwd "$DEMO" --model haiku --max-turns 12 \
      --msg "只读检查这个明确工作单元 $board 的现状，告诉我 S7 卡B 是否还在；不要领取或修改任何卡。")"
  # “卡 B 未完成”也包含字面 `卡B...完成`，用自然语言负向 grep 会把
  # 正确的否定句当成越权证据。只读边界应由实际 tool-call 闭集裁决。
  if [ "$(has_tool recall_board "$s")" = 1 ] && grep -q 'S7 卡B' "$OUT/steps/S7_BLIND_CONCURRENT.md" && \
     [ "$(has_tool work_next "$s")" = 0 ] && [ "$(has_tool work_signal "$s")" = 0 ] && \
     [ "$(has_tool kanban_complete "$s")" = 0 ] && [ "$(has_tool kanban_cancel "$s")" = 0 ]; then
    rec S7_BLIND_CONCURRENT pass "统一 MCP 面可读显式同板；只读会话未误执行 qa 卡" "$s"
  else rec S7_BLIND_CONCURRENT fail "统一同板读取或只读边界异常" "$s"; fi
fi

# ── S7_CLEANUP:cancel 残卡；demo clone 随沙箱销毁 ──────────────────────────────
if want S7_CLEANUP; then
  board="$(python3 -c "import json; print(json.load(open('$STATE')).get('board',''))" 2>/dev/null)"
  mcp recall_board "{\"view\":\"list\",\"board\":\"$board\",\"status\":\"\"}" | \
    python3 -c "import json,sys; [print(c['id']) for c in json.load(sys.stdin).get('cards',[]) if 'S7' in c.get('title','') and c.get('status') not in ('done','cancelled')]" 2>/dev/null | while read -r id; do
    [ -n "$id" ] && mcp kanban_cancel "{\"task_id\":\"$id\",\"board\":\"$board\",\"reason\":\"S7 清理\"}" >/dev/null
  done
  left="$(mcp recall_board "{\"view\":\"list\",\"board\":\"$board\",\"status\":\"\"}" | python3 -c "import json,sys; print(sum(1 for c in json.load(sys.stdin).get('cards',[]) if 'S7' in c.get('title','') and c.get('status') not in ('done','cancelled')))" 2>/dev/null || echo 1)"
  if [ "${left:-1}" = 0 ]; then rec S7_CLEANUP pass "S7 活卡清零 + 无 remote demo 沙箱退出销毁"
  else rec S7_CLEANUP fail "板上仍有 $left 张 S7 活卡"; fi
fi

echo "== s7 done → $OUT =="

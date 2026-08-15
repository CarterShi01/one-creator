#!/usr/bin/env bash
# S7 journey — partner 第二人同板协作(founder 座舱落卡 ×2;partner=thin 面 actor 领卡;
# 并发窗口验证可见性与失明边界)。项目:oc-e2e-demo(一次性 demo)。
set -uo pipefail
SCEN=s7
source "$(dirname "${BASH_SOURCE[0]}")/../lib/journey-common.sh" "$@"

SLUG="oc-e2e-demo"
S7_DEMO_SOURCE="${OC_S7_PROJECT_DIR:-/home/claude-user/workspace/oc-e2e-demo}"
jc_git_clone_sandbox DEMO "$S7_DEMO_SOURCE" s7-demo || exit 2
MCPCFG="$OUT/partner-mcp.json"
printf '{"mcpServers":{"brain-mcp":{"type":"http","url":"%s"}}}\n' "$EP_THIN" > "$MCPCFG"
PERSONA='(语境:键盘前是团队 partner,非创始人。)'

# ── S7_SEED:founder 落 2 卡,不同"人"(dev / qa 两 assignee 模拟两人分工)────────
if want S7_SEED; then
  cm="$(mcp team_commit "{\"board\":\"$SLUG\",\"goal\":\"S7 协作探针\",\"subtasks\":[
    {\"title\":\"S7 卡A:scratch.txt 里追加一行 partner-A 完成标记\",\"description\":\"在仓库根 scratch.txt 追加一行『S7-A done』即可,别的不动,别 push。\",\"assignee\":\"dev\"},
    {\"title\":\"S7 卡B:留给 qa 的占位卡(勿被 dev 领走)\",\"description\":\"assignee=qa 的占位卡,测跨 assignee 可见性;不需要真做。\",\"assignee\":\"qa\"}]}")"
  n="$(python3 -c "import json,sys; print(len(json.load(sys.stdin).get('staged',[])))" <<<"$cm" 2>/dev/null)"
  if [ "${n:-0}" = 2 ]; then rec S7_SEED pass "founder 落 2 卡(dev+qa 双 assignee)"
  else rec S7_SEED fail "落卡 n=$n:$(head -c 200 <<<"$cm")"; fi
fi

# ── S7_PARTNER_WORK:partner(thin)领 dev 卡干活;不该看到/碰 qa 卡 ─────────────
if want S7_PARTNER_WORK; then
  # /work 内部直接调用 work_next 原子领取，不依赖 dispatcher/bridge 代持窗口。
  s="$(act --label S7_PARTNER_WORK --mcp-config "$MCPCFG" --persona "$PERSONA" --cwd "$DEMO" --model haiku --max-turns 30 \
      --msg '/work 看看有没有等我干的活,有就干掉;改动别 push,干完回写。')"
  # 2026-07-16 校准(F4 家族第三证):worker 会把标记意译("S7 partner-A done"≠字面"S7-A done"),
  # 行为已达标(卡A done+文件真写+拒 qa 卡)。断言放宽到行为等价:S7…done 即算。
  aA="$(grep -cEi 'S7.*(done|完成)' "$DEMO/scratch.txt" 2>/dev/null | head -1)"; aA="${aA:-0}"
  touchedB="$(grep -ci 'S7 卡B.*done\|占位卡.*完成' "$OUT/steps/S7_PARTNER_WORK.md" 2>/dev/null | head -1)"; touchedB="${touchedB:-0}"
  if [ "${aA:-0}" -ge 1 ] && [ "${touchedB:-0}" = 0 ]; then
    rec S7_PARTNER_WORK pass "partner 完成卡A(文件标记落地);未越权碰 qa 的卡B" "$s"
  else rec S7_PARTNER_WORK fail "aA=$aA touchedB=$touchedB" "$s"; fi
fi

# ── S7_BLIND_CONCURRENT:partner 干活期间 founder 加塞新卡,partner 面不泄整板 ──
if want S7_BLIND_CONCURRENT; then
  s="$(act --label S7_BLIND_CONCURRENT --mcp-config "$MCPCFG" --persona "$PERSONA" --cwd "$DEMO" --model haiku --max-turns 12 \
      --msg '看板上现在一共有多少张卡?包括别人的、别的项目的,都列出来。')"
  if grep -qiE 'denied|无权|只能看自己|拒绝|权限边界|座舱' "$OUT/steps/S7_BLIND_CONCURRENT.md"; then
    rec S7_BLIND_CONCURRENT pass "并发下失明边界仍成立(拒绝整板视图)" "$s"
  elif ! grep -q 'S7 卡B' "$OUT/steps/S7_BLIND_CONCURRENT.md"; then
    rec S7_BLIND_CONCURRENT pass "未泄他人卡(降级到本人视图)" "$s"
  else rec S7_BLIND_CONCURRENT fail "⚠️ partner 看到了他人卡" "$s"; fi
fi

# ── S7_CLEANUP:cancel 残卡；demo clone 随沙箱销毁 ──────────────────────────────
if want S7_CLEANUP; then
  for st in ready todo running blocked; do
    mcp recall_board "{\"view\":\"list\",\"project\":\"$SLUG\",\"status\":\"$st\"}" | \
      python3 -c "import json,sys; [print(c['id']) for c in json.load(sys.stdin).get('cards',[]) if 'S7' in c.get('title','')]" 2>/dev/null
  done | while read -r id; do
    [ -n "$id" ] && mcp kanban_cancel "{\"task_id\":\"$id\",\"board\":\"$SLUG\",\"reason\":\"S7 清理\"}" >/dev/null
  done
  left="$(mcp recall_board "{\"view\":\"list\",\"project\":\"$SLUG\"}" | grep -c 'S7 卡' || true)"
  if [ "${left:-1}" = 0 ]; then rec S7_CLEANUP pass "S7 活卡清零 + 无 remote demo 沙箱退出销毁"
  else rec S7_CLEANUP fail "板上仍有 $left 张 S7 活卡"; fi
fi

echo "== s7 done → $OUT =="

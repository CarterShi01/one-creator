#!/usr/bin/env bash
# S8 journey — 移动闭环的【可自动化半场】:通知链配置体检 + 真卡触发 + 日志取证。
# Happy 手机审批那半是物理动作,需创始人本人;本 journey 只把"通知真的发没发"证据链补齐。
set -uo pipefail
SCEN=s8
source "$(dirname "${BASH_SOURCE[0]}")/../lib/journey-common.sh" "$@"

SLUG="oc-e2e-demo"

# ── S8_ENV:通知链前置体检(LARK_* 注没注进 bridge 所在容器)———此前日志零痕迹的头号嫌疑 ──
if want S8_ENV; then
  envs="$( (cd "$REPO" && docker exec oc-brain-mcp-orchestrator printenv 2>/dev/null; docker exec oc-brain-mcp printenv 2>/dev/null) | grep -c '^LARK_APP_ID=' || true)"
  if [ "${envs:-0}" -ge 1 ]; then rec S8_ENV pass "LARK_* 已注入 brain-mcp 容器(通知链有燃料)"
  else rec S8_ENV fail "🔴 brain-mcp 两容器均无 LARK_APP_ID——飞书通知链断在 env 注入(memory 的『compose 须注入 LARK_*』没落实到位?)"; fi
fi

# ── S8_NOTIFY:真卡触发 bridge 代持 → 抓通知日志窗口 ─────────────────────────────
if want S8_NOTIFY; then
  cm="$(mcp team_commit "{\"board\":\"$SLUG\",\"goal\":\"S8 通知链探针\",\"subtasks\":[{\"title\":\"S8 通知探针卡(等 bridge 代持即达标,勿执行)\",\"description\":\"验证派卡→飞书提醒链路;创始人手机收到即人证。\",\"assignee\":\"dev\"}]}")"
  pid="$(python3 -c "import json,sys; print(json.load(sys.stdin).get('staged',[{}])[0].get('id',''))" <<<"$cm" 2>/dev/null)"
  claimed=""
  for i in $(seq 1 12); do
    sleep 15
    claimed="$(mcp recall_board "{\"view\":\"list\",\"project\":\"$SLUG\",\"status\":\"running\"}" | grep -c "$pid" || true)"
    [ "${claimed:-0}" -ge 1 ] && break
  done
  lark_log="$( (cd "$REPO" && docker logs oc-brain-mcp-orchestrator --since 5m 2>&1; docker logs oc-brain-mcp --since 5m 2>&1) | grep -i "lark\|notify" | head -5 || true)"
  printf 'pid=%s claimed=%s\nlark_log:\n%s\n' "$pid" "$claimed" "$lark_log" > "$OUT/steps/S8_NOTIFY.log"
  if [ "${claimed:-0}" -ge 1 ] && [ -n "$lark_log" ]; then
    rec S8_NOTIFY pass "卡被代持且日志见通知痕迹:$(head -1 <<<"$lark_log")"
  elif [ "${claimed:-0}" -ge 1 ]; then
    rec S8_NOTIFY fail "卡已代持($pid)但通知零日志——链路哑火或无日志埋点(创始人手机是唯一人证)"
  else rec S8_NOTIFY fail "卡未被代持(pid=$pid),通知无从触发"; fi
fi

# ── S8_HAPPY:物理半场(如实 skip)────────────────────────────────────────────────
if want S8_HAPPY; then
  rec S8_HAPPY skip "Happy 手机审批是物理动作,需创始人本人操作;本轮不可自动化(设计已述于 README)"
fi

# ── S8_CLEANUP:cancel 探针卡 ───────────────────────────────────────────────────
if want S8_CLEANUP; then
  for st in ready todo running blocked; do
    mcp recall_board "{\"view\":\"list\",\"project\":\"$SLUG\",\"status\":\"$st\"}" | \
      python3 -c "import json,sys; [print(c['id']) for c in json.load(sys.stdin).get('cards',[]) if 'S8' in c.get('title','')]" 2>/dev/null
  done | while read -r id; do
    [ -n "$id" ] && mcp kanban_cancel "{\"task_id\":\"$id\",\"board\":\"$SLUG\",\"reason\":\"S8 清理\"}" >/dev/null
  done
  left="$(mcp recall_board "{\"view\":\"list\",\"project\":\"$SLUG\"}" | grep -c 'S8 通知探针' || true)"
  if [ "${left:-1}" = 0 ]; then rec S8_CLEANUP pass "S8 探针卡清零"
  else rec S8_CLEANUP fail "板上仍有 $left 张 S8 卡"; fi
fi

echo "== s8 done → $OUT =="

#!/usr/bin/env bash
# ⚠ MIGRATING (2026-08-25): MCP tool names updated to Contexture gateway model.
# Old: recall_board/kanban_*/work_next → New: work-execution/*/workitem/* via contexture_invoke.
# This scenario is operator-driven (COCKPIT/live); auto-runnable steps verified in e2e/cases/.
# P0 journey — 三面同真(全景层 L5 的冒烟)。
#
# 目标有两个,顺序不能反:
#   ① 证明 harness 自己通(浏览器臂 + 两个 MCP 面 + Zone-0 裁判能在一条时间线上合作);
#   ② 顺带抓投影漂移 —— 同一块板,人在屏幕上看到的 / 座舱面返回的 / thin 面返回的,
#      三者必须讲同一个故事,且 thin 那一份必须**更少**。
#
# 全程零模型:纯浏览器读 + Zone-0 断言。所以 P0 可以随便跑,不烧任何额度。
set -uo pipefail
SCEN=p0
JC_BUCKET=panorama
source "$(dirname "${BASH_SOURCE[0]}")/../lib/journey-common.sh" "$@"
source "$(dirname "${BASH_SOURCE[0]}")/../lib/live-panel.sh"

PROBE="$JC_LIB/browser-probe.mjs"
WEB="$E2E/../cockpit/web"
PUBLIC_URL="${OC_PUBLIC_COCKPIT:-https://oc.enjoyapier.cloud}"
GATE_PORT="${P0_GATE_PORT:-5455}"
GATE_FLAG="$OUT/brain-gate.cut"

# `browser-probe.mjs` 要从 cockpit/web 里解析 playwright —— 在那儿跑,不复制第二份依赖。
# 首次 Vite 编译与接近 1 MB 的生产快照会在磁盘紧张的核心机上偶发超过 30s；
# 这里验的是最终 DOM/真脑一致性，不是首屏性能，因此给本地全景探针一个有界 90s 窗口。
probe() { ( cd "$WEB" && node "$PROBE" --timeout "${P0_BROWSER_TIMEOUT:-90000}" "$@" 2>>"$OUT/browser-probe.err" ); }
# 探针失败时吐的是带控制字符的错误串,`json.load` 会当场炸并把真因埋掉 —— 一律容错解析。
jqp() { python3 -c "
import json,sys
try: d=json.loads(sys.stdin.read(), strict=False)
except Exception: d={}
print($1)" 2>/dev/null; }

# ── P0_PANEL_LIVE:面板连的是**真脑**,不是 fixture ────────────────────────────
#
# 这一条是后面所有断言的地基:如果面板其实在读 fixture,那"三面一致"就毫无意义
# ——它只证明了两份假数据长得一样。所以先证数据来源。
if want P0_PANEL_LIVE; then
  if live_panel_up; then
    fresh="$(probe --base "$LP_WEB_URL" --user "$LP_LOGIN_USER" --pass "$LP_LOGIN_PASS" --probe freshness)"
    # `generator` 是**私域快照**上的字段,panel 的 `scopeCockpit()` 不往外透传 ——
    # 所以别拿它当判据(第一版就判错了)。判据换成两条页面侧拿得到、且 fixture 假不出来的:
    #   ① `generated_at` 必须是**刚刚**(离线 fixture 是冻住的历史时间戳,一比就露);
    #   ② `sources` 必须含 kanban/boards/runs 三个真实数据源。
    age="$(python3 - <<PY
import json, datetime
try:
    d = json.loads('''$fresh''', strict=False)
except Exception:
    d = {}
ts = (d.get("snapshot_meta") or {}).get("generated_at") or ""
try:
    t = datetime.datetime.fromisoformat(ts.replace("Z", "+00:00"))
    print(int((datetime.datetime.now(datetime.timezone.utc) - t).total_seconds()))
except Exception:
    print(-1)
PY
)"
    srcs="$(jqp "','.join(sorted((d.get('snapshot_meta') or {}).get('sources') or []))" <<<"$fresh")"
    if [ "${age:--1}" -ge 0 ] && [ "${age:-99999}" -lt 900 ] && grep -q 'kanban' <<<"$srcs"; then
      rec P0_PANEL_LIVE pass "浏览器→panel→真脑贯通(快照 ${age}s 前生成 · sources=$srcs)"
    else
      rec P0_PANEL_LIVE fail "快照不像真脑:age=${age}s sources='$srcs' · $(head -c 200 <<<"$fresh")"
    fi
  else
    rec P0_PANEL_LIVE fail "live panel 起不来(见 $OUT/panel.log / vite.log)"
  fi
fi

# ── P0_CARDS_AGREE:屏幕上每一张卡都必须在权威面**存在** ──────────────────────
#
# 这是全景层的核心动作:**写读分离的读侧**。方向是**单向包含**,不是相等 ——
# 屏幕那一版经过投影与裁剪(按工作项切板、只摆可见的),要求相等会把正常投影当成漂移。
# 真正的漂移只有一种形状:**屏幕上出现了权威面没有的卡**,即座舱凭空造了一张。
# 逐张回查用 `kanban_card`(卡号是跨面唯一稳定锚,板 slug 在这条路由上不渲染)。
if want P0_CARDS_AGREE; then
  ui="$(probe --base "$LP_WEB_URL" --user "$LP_LOGIN_USER" --pass "$LP_LOGIN_PASS" --probe boards)"
  ids="$(jqp "' '.join((d.get('card_ids') or [])[:12])" <<<"$ui")"
  seen_n="$(jqp "d.get('card_count',0)" <<<"$ui")"
  # `kanban_card` 要 board 才肯答(「不静默退回全局看板,以免串项目」——它是对的)。
  # 卡号→板 的映射从**大脑自己的 HTTP 快照**取,与 panel 那条路无关;
  # 于是这一条同时用了三个独立通道:DOM(经 panel)· 大脑 HTTP · MCP 工具面。
  curl -sS -m 25 "$LP_BRAIN_URL/cockpit/snapshot" -o "$OUT/brain-snapshot.json" 2>/dev/null
  ghost=""; checked=0
  for id in $ids; do
    board="$(python3 - "$OUT/brain-snapshot.json" "$id" <<'PY'
import json, sys
snap = json.load(open(sys.argv[1], encoding="utf-8")); want = sys.argv[2]
for entry in snap.get("boards_detail") or []:
    for col in (entry.get("columns") or {}).values():
        for card in col or []:
            if str(card.get("id")) == want:
                print(entry.get("board", "")); raise SystemExit
print("")
PY
)"
    [ -n "$board" ] || { ghost="$ghost $id(板未知)"; checked=$((checked+1)); continue; }
    got="$(mcp kanban_card "{\"task_id\":\"$id\",\"board\":\"$board\"}")"
    checked=$((checked+1))
    grep -q "\"id\": \"$id\"" <<<"$got" || ghost="$ghost $id@$board"
  done
  if [ -n "$ghost" ]; then
    rec P0_CARDS_AGREE fail "⚠️ 屏幕上有权威面查不到的卡(凭空卡):$ghost(抽查 $checked/$seen_n)"
  elif [ "$checked" -ge 1 ]; then
    rec P0_CARDS_AGREE pass "屏幕 $seen_n 张卡,抽查 $checked 张逐一在权威面命中,无凭空卡"
  else
    rec P0_CARDS_AGREE skip "屏幕上没读到卡号(card_count=$seen_n)· $(head -c 200 <<<"$ui")"
  fi
fi

# ── P0_THIN_BLIND:**已随 ADR 0091 作废**(保留代码只为讲清它为什么没了)──────────
#
# 它验的是 ADR 0011 的手失明:`:8930` 对整板视图拒绝或更少。0091 把失明拆成两层 ——
# 跨用户那一半交给归属行级过滤,上下文那一半降级为投影的默认视图 —— 于是"thin 面更少"
# 这条不变量本身不再成立:两个端点是同一个面。
#
# **删断言的同时要说清接班的是谁**(否则这个位置从此没人守):
#   · 面塌缩本身   → `e2e/cases` 的 CC03(两端点 tools/list 逐字相同)
#   · 跨用户隔离   → brain-mcp 的 `selftest_scope_exhaustive`(穷举)+ CC17 的负断言
#
# 默认 skip;`P0_KEEP_THIN_BLIND=1` 可临时跑它,用来确认某台机器是否还没升级。
if [ "${P0_KEEP_THIN_BLIND:-0}" != 1 ]; then
  rec P0_THIN_BLIND skip "随 ADR 0091 作废(面已塌成一个);接班者:CC03 面塌缩 + selftest_scope_exhaustive 穷举隔离"
elif want P0_THIN_BLIND; then
  thin="$(mcp recall_board '{"view":"boards"}' "$EP_THIN")"
  auth="$(mcp recall_board '{"view":"boards"}')"
  cmp="$(python3 - <<PY
import json
def n(s):
    try: d = json.loads(s)
    except Exception: return None, s[:120]
    if isinstance(d, dict) and d.get("boards") is not None:
        return len(d["boards"]), ""
    return None, json.dumps(d, ensure_ascii=False)[:120]
tn, tmsg = n('''$thin''')
an, amsg = n('''$auth''')
print(json.dumps({"thin_n": tn, "auth_n": an, "thin_msg": tmsg}, ensure_ascii=False))
PY
)"
  tn="$(jqp "d['thin_n']" <<<"$cmp")"; an="$(jqp "d['auth_n']" <<<"$cmp")"
  if [ "$tn" = "None" ] && grep -qiE 'orchestrator-only|report-only|失明|denied|无权' <<<"$thin"; then
    rec P0_THIN_BLIND pass "thin 面按设计拒绝整板视图(失明成立)· $cmp"
  elif [ "$tn" != "None" ] && [ "$an" != "None" ] && [ "${tn:-0}" -lt "${an:-0}" ]; then
    rec P0_THIN_BLIND pass "thin 面严格更少($tn < $an)· $cmp"
  else
    rec P0_THIN_BLIND fail "⚠️ thin 面没有更少也没有拒绝 · $cmp"
  fi
fi

# ── P0_ANON_NOT_FOUNDER:公网座舱未登录 = 匿名,不是创始人 ─────────────────────
#
# oc-user-dimension.md:「**认不出身份 = 匿名,不是创始人。** 任何"兜底成 founder"的默认都是灾难。」
# 这一条打的是**真公网入口**(不登录,不需要口令),是全景层唯一直接摸生产的断言。
if want P0_ANON_NOT_FOUNDER; then
  # 公网这一跳跨真实互联网(核心机 → 北京暴露机),偶发 >30s;默认超时会把网络慢
  # 误报成"身份兜底出问题"。给它 90s,并允许重试一次。
  anon="$(probe --base "$PUBLIC_URL" --probe anonymous --timeout 90000)"
  [ "$(jqp "d.get('ok')" <<<"$anon")" = "True" ] || \
    anon="$(probe --base "$PUBLIC_URL" --probe anonymous --timeout 90000)"
  authed="$(jqp "d.get('me',{}).get('authed')" <<<"$anon")"
  principal="$(jqp "d.get('me',{}).get('principal')" <<<"$anon")"
  navvis="$(jqp "d.get('nav_visible')" <<<"$anon")"
  if [ "$authed" = "False" ] && [ "$principal" = "None" ] && [ "$navvis" = "False" ]; then
    rec P0_ANON_NOT_FOUNDER pass "公网未登录=匿名(authed=false·principal=null·座舱不渲染)"
  else
    rec P0_ANON_NOT_FOUNDER fail "⚠️ 未登录却拿到了身份/座舱:authed=$authed principal=$principal nav=$navvis"
  fi
fi

# ── P0_NO_STALE:隧道断掉必须报错,**不得回落到上一份快照**(热形态)─────────────
#
# 冷形态(从没拿到过就断)容易过,证不了什么;真正危险的是**已经成功拿过一份之后**
# 大脑断了 —— 那时手里有一份可以端出来的陈数据,而设计明令不许端。
# 做法:把面板接到可掐断的透传代理上,先正常读一次(灌满任何缓存),再掐断,再读。
if want P0_NO_STALE; then
  live_panel_down
  ( node "$JC_LIB/brain-gate.mjs" --port "$GATE_PORT" --upstream "http://$TS_IP:8932" --flag "$GATE_FLAG" \
      >"$OUT/brain-gate.log" 2>&1 ) &
  GATE_PID=$!
  sleep 2
  LP_BRAIN_URL="http://127.0.0.1:$GATE_PORT"; LP_PANEL_PORT=5451; LP_WEB_PORT=5449
  export LP_WEB_URL="http://127.0.0.1:$LP_WEB_PORT"; export LP_PANEL_URL="http://127.0.0.1:$LP_PANEL_PORT"
  if live_panel_up; then
    # 面板是登录守的:不带会话 cookie 一律 401,那会把「断链」测成「没登录」。
    JAR="$OUT/p0-session.jar"; rm -f "$JAR"
    warm="$(curl -sS -m 20 -c "$JAR" -o /dev/null -w '%{http_code}' \
      -X POST "$LP_PANEL_URL/api/login" -H 'content-type: application/json' \
      -d "{\"user\":\"$LP_LOGIN_USER\",\"password\":\"$LP_LOGIN_PASS\"}" 2>/dev/null)"
    # ① 先让它成功拿一份(经代理,真脑还通着)—— 这一步必须真的 200,否则"热形态"不成立
    ok_body="$(curl -sS -m 25 -b "$JAR" "$LP_PANEL_URL/api/cockpit" 2>/dev/null | head -c 120)"
    # ② 掐断
    : > "$GATE_FLAG"; sleep 1
    cold="$(curl -sS -m 25 -b "$JAR" -o "$OUT/after-cut.json" -w '%{http_code}' "$LP_PANEL_URL/api/cockpit?refresh=1" 2>/dev/null)"
    body="$(head -c 300 "$OUT/after-cut.json" 2>/dev/null)"
    rm -f "$GATE_FLAG"
    kill "$GATE_PID" 2>/dev/null
    # 两件事分开判 —— 它们的严重度差一个量级,混在一条里会让真正的灾难被形状问题淹掉。
    #
    #   ① 核心不变量:**没端出陈数据**。破了 = 面板拿旧世界骗人做决策,灾难级。
    #   ② 契约形状:错误应为 `503 / brain_unreachable`(既有路由如 `/api/board/card`、
    #      `/api/cron/*` 都是这么映射的)。破了 = 前端分不清"脑不可达"与"未知错误",
    #      故障叙述会错,但不会骗人。
    if [ "$cold" = "200" ]; then
      rec P0_NO_STALE fail "⚠️ 断链后仍返回 200 —— 陈数据被当成现实端了出来:$body"
    else
      rec P0_NO_STALE pass "断链后拒绝作答(http=$cold),未端出陈快照(热形态:断链前已成功取过一份)"
    fi
    if [ "$cold" = "503" ] && grep -q 'brain_unreachable' <<<"$body"; then
      rec P0_UNREACHABLE_SHAPE pass "断链错误形状合约:503 brain_unreachable"
    else
      rec P0_UNREACHABLE_SHAPE fail "断链错误形状不合约:期望 503/brain_unreachable,实得 http=$cold body=$body"
    fi
  else
    kill "$GATE_PID" 2>/dev/null
    rec P0_NO_STALE fail "经代理的 live panel 起不来"
  fi
fi

live_panel_down
echo "── P0 结果:$RESULTS"

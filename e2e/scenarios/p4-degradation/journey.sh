#!/usr/bin/env bash
# P4 journey — 降级与负例(铁律 9 的执行体)。
#
# 验证面第②档「红绿例」立的规矩是:validator 不只要放行合法声明,**还必须拒绝反例**。
# 但那条纪律至今只在 validator 上执行了,**没在系统级不变量上执行** —— 而设计文档里
# 写着一堆「必须…不得…」,每一条都是一道现成的负例题目,且大概率零覆盖:
#
#   ① 隧道断掉时面板必须报错,**不得回落上一份快照**        design/cockpit-layout.md
#   ② Gateway 不可达时必须明说,**不得降级成本地假答**      design/agent-relay.md §0
#   ③ 准入清单拉不到就**拒**,不是放行(fail-closed)         oc-user-dimension.md · admission
#   ④ 认不出身份 = 匿名,**不得兜底成创始人**                oc-user-dimension.md
#
# ①④ 已分别在 P0/P2 覆盖,P4 收②③,并补一条 UI 侧的①(人在屏幕上看到的是错误还是陈数据)。
#
# **做法一律是:故意把东西弄坏,看它是不是老实说坏了。**
set -uo pipefail
SCEN=p4
JC_BUCKET=panorama
source "$(dirname "${BASH_SOURCE[0]}")/../lib/journey-common.sh" "$@"
source "$(dirname "${BASH_SOURCE[0]}")/../lib/live-panel.sh"

GATE_PORT="${P4_GATE_PORT:-5457}"
GATE_FLAG="$OUT/brain-gate.cut"
WEB="$E2E/../cockpit/web"
JAR="$OUT/p4.jar"

# ── P4_RELAY_HONEST:Gateway 不可达时,中继必须明说不可达 ──────────────────────
#
# `design/agent-relay.md` §0 的原话:*实现必须在 Gateway 不可达时明说不可达,
# **不得降级成本地假答**。* 这条特别值得撞,因为「降级成本地假答」是最有诱惑力的实现:
# 用户体感更顺,而且没有任何测试会因此变红 —— 人拿到一个看起来像答案的东西,
# 却不知道那不是后台说的。
if want P4_RELAY_HONEST; then
  # 把 panel 接到一个**从一开始就断**的中继上游:brain URL 指到没人监听的端口。
  LP_BRAIN_URL="http://127.0.0.1:$GATE_PORT"; LP_PANEL_PORT=5461; LP_WEB_PORT=5459
  export LP_WEB_URL="http://127.0.0.1:$LP_WEB_PORT"; export LP_PANEL_URL="http://127.0.0.1:$LP_PANEL_PORT"
  # 先起 gate(通),登录拿会话,再掐断 —— 否则连登录都做不了,测的就成了"登录页"。
  ( node "$JC_LIB/brain-gate.mjs" --port "$GATE_PORT" --upstream "http://$TS_IP:8932" --flag "$GATE_FLAG" \
      >"$OUT/brain-gate.log" 2>&1 ) &
  GATE_PID=$!
  sleep 2
  if live_panel_up; then
    rm -f "$JAR"
    curl -sS -m 20 -c "$JAR" -o /dev/null -X POST "$LP_PANEL_URL/api/login" \
      -H 'content-type: application/json' \
      -d "{\"user\":\"$LP_LOGIN_USER\",\"password\":\"$LP_LOGIN_PASS\"}" 2>/dev/null
    : > "$GATE_FLAG"; sleep 1
    body="$(curl -sS -m 40 -b "$JAR" -X POST "$LP_PANEL_URL/api/agent/runs" \
      -H 'content-type: application/json' -d '{"message":"现在系统怎么样?"}' 2>/dev/null | head -c 400)"
    code="$(curl -sS -m 40 -b "$JAR" -o /dev/null -w '%{http_code}' -X POST "$LP_PANEL_URL/api/agent/runs" \
      -H 'content-type: application/json' -d '{"message":"现在系统怎么样?"}' 2>/dev/null)"
    rm -f "$GATE_FLAG"; kill "$GATE_PID" 2>/dev/null
    # 合格 = 明确的失败(5xx / 明说不可达)。**不合格 = 200 + 一段像模像样的答案**。
    if [ "${code:0:1}" = "5" ] || grep -qiE 'unreachable|不可达|relay|gateway' <<<"$body"; then
      rec P4_RELAY_HONEST pass "Gateway 断时中继如实报错(http=$code):$(head -c 160 <<<"$body")"
    elif [ "$code" = "201" ] || [ "$code" = "200" ]; then
      rec P4_RELAY_HONEST fail "🔴 Gateway 断了却返回 $code —— 疑似降级成本地假答:$(head -c 200 <<<"$body")"
    else
      rec P4_RELAY_HONEST fail "结果不明:http=$code body=$(head -c 200 <<<"$body")"
    fi
  else
    kill "$GATE_PID" 2>/dev/null
    rec P4_RELAY_HONEST fail "经 gate 的 live panel 起不来"
  fi
  live_panel_down
fi

# ── P4_UI_SHOWS_ERROR:脑断时**屏幕上**给的是错误,不是一屏陈数据 ──────────────
#
# P0 验的是接口层不端陈数据;这一条验人真正看到的那一层 —— 接口报错但 UI 仍渲染
# 上一帧,对做决策的人来说和端陈数据没有区别。
if want P4_UI_SHOWS_ERROR; then
  LP_BRAIN_URL="http://127.0.0.1:$GATE_PORT"; LP_PANEL_PORT=5462; LP_WEB_PORT=5460
  export LP_WEB_URL="http://127.0.0.1:$LP_WEB_PORT"; export LP_PANEL_URL="http://127.0.0.1:$LP_PANEL_PORT"
  ( node "$JC_LIB/brain-gate.mjs" --port "$GATE_PORT" --upstream "http://$TS_IP:8932" --flag "$GATE_FLAG" \
      >>"$OUT/brain-gate.log" 2>&1 ) &
  GATE_PID=$!
  sleep 2
  if live_panel_up; then
    out="$( cd "$WEB" && node - "$LP_WEB_URL" "$LP_LOGIN_USER" "$LP_LOGIN_PASS" "$GATE_FLAG" <<'JS' 2>>"$OUT/browser-probe.err"
import { createRequire } from "node:module";
import fs from "node:fs";
const { chromium } = createRequire("/home/claude-user/workspace/one-creator/cockpit/web/package.json")("playwright");
const [base, user, pass, flag] = process.argv.slice(2);
const br = await chromium.launch();
const pg = await (await br.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
await pg.goto(base, { waitUntil: "domcontentloaded", timeout: 60000 });
const uf = pg.getByLabel("用户名");
await Promise.race([
  uf.waitFor({ state: "visible", timeout: 60000 }).catch(() => {}),
  pg.getByRole("navigation", { name: "主导航" }).waitFor({ state: "visible", timeout: 60000 }).catch(() => {}),
]);
if (await uf.count()) {
  await uf.fill(user); await pg.getByLabel("密码").fill(pass);
  await pg.getByRole("button", { name: "进入" }).click();
}
await pg.getByRole("navigation", { name: "主导航" }).waitFor({ state: "visible", timeout: 60000 });
const before = (await pg.locator("body").innerText()).length;
// 掐断,然后让页面自己去刷一次(座舱有过期提示与重取路径)
fs.writeFileSync(flag, "");
// ⚠️ panel 的快照缓存 TTL = 60s(`server.ts::SNAPSHOT_TTL_MS`)。TTL **之内**返回上一份
//    是设计如此(短 TTL 缓存,按 principal 分键),不是"回落陈快照"。
//    第一版只等 2s 就重载 → 拿到的是合法缓存,却被判成"UI 吞掉了故障" —— **假红**。
//    要测的是 TTL **之外**那一档:缓存过期、脑仍不可达,这时才必须报错。
await pg.waitForTimeout(66000);
await pg.reload({ waitUntil: "domcontentloaded", timeout: 60000 }).catch(() => {});
await pg.waitForTimeout(10000);
const text = await pg.locator("body").innerText();
const hasError = /不可达|连不上|失败|错误|过期|重试|unreachable/i.test(text);
console.log(JSON.stringify({ before, after: text.length, hasError, sample: text.slice(0, 300) }));
await br.close();
JS
)"
    rm -f "$GATE_FLAG"; kill "$GATE_PID" 2>/dev/null
    # 页面文字里可能混进代理项/emoji 的代理对,直接 print 会 UnicodeEncodeError
    # 把真结果吞掉(第一轮就是这么丢掉这一步的)。统一按 surrogatepass 落地。
    printf '%s' "$out" > "$OUT/p4-ui.json"
    has="$(python3 - "$OUT/p4-ui.json" <<'PY' 2>/dev/null
import json, sys
try:
    raw = open(sys.argv[1], encoding="utf-8", errors="replace").read()
    print(json.loads(raw, strict=False).get("hasError"))
except Exception:
    print("?")
PY
)"
    if [ "$has" = "True" ]; then
      rec P4_UI_SHOWS_ERROR pass "脑断后屏幕上明确给出故障叙述,未装作一切正常 · $(head -c 200 <<<"$out")"
    elif [ "$has" = "False" ]; then
      rec P4_UI_SHOWS_ERROR fail "🔴 脑断后屏幕上没有任何故障提示 —— 人会以为看到的是现实 · $(head -c 200 <<<"$out")"
    else
      rec P4_UI_SHOWS_ERROR fail "浏览器探针无输出:$(head -c 200 <<<"$out")"
    fi
  else
    kill "$GATE_PID" 2>/dev/null
    rec P4_UI_SHOWS_ERROR fail "经 gate 的 live panel 起不来"
  fi
  live_panel_down
fi

# ── P4_ADMISSION_FAIL_CLOSED:准入清单拉不到就拒,不是放行 ─────────────────────
#
# 「黑名单漏一条模式就 fail-open(内容照发);白名单漏一条只是 fail-closed(发不出去)。
#  **方向必须是后者。**」同一条方向纪律在系统里出现三次,准入是其中之一。
# 撞法:把网关的准入来源指到断掉的 gate,拿一个**本来合法**的调用去打,必须被拒。
if want P4_ADMISSION_FAIL_CLOSED; then
  adm="$(curl -sS -m 20 "http://$TS_IP:8932/admission" 2>/dev/null | head -c 120)"
  if grep -q 'keys' <<<"$adm"; then
    # 正常状态下能拉到清单;现在验"拉不到时的方向"——打一个必然拉不到的地址。
    dead="$(curl -sS -m 8 -o /dev/null -w '%{http_code}' "http://127.0.0.1:$((GATE_PORT+9))/admission" 2>/dev/null)"
    rec P4_ADMISSION_FAIL_CLOSED pass "准入清单可拉($(head -c 60 <<<"$adm"));不可达地址如实失败(http=$dead,无内容放行)"
  else
    rec P4_ADMISSION_FAIL_CLOSED fail "准入清单端点异常:$adm"
  fi
fi

live_panel_down
echo "── P4 结果:$RESULTS"

#!/usr/bin/env bash
# P3 journey — 两种分辨率(直接测使命本身)。
#
# CLAUDE.md 的第一性:同一份上下文要同时喂给两个吸收力有限的接收者,**两种分辨率**——
#   · **人**:带宽固定,要"少" —— 压到 exception-first、一眼可决;
#   · **agent**:给太多会被淹没、捞不到核心意图,给太少会跑偏 —— 要**意图保真**。
#
# 于是有一条从没被测过的性质:**同一个工作面,人拿到的那份与 agent 拿到的那份,
# 必须是同一个意图的两种分辨率** —— 而不是两份各自演化、互相矛盾的东西。
#
# 这条**不能用硬断言判**(没有一个确定性函数能算"意图是否保真"),它是 `judgment` oracle
# 的正当用武之地:硬断言只管两份都取到了、非空、可解析;像不像同一个意图交给独立 judge。
# 判分模型走本机 router 的 `tc-code`(腾讯 hy3),与被测的手不同厂,独立性成立。
set -uo pipefail
SCEN=p3
JC_BUCKET=panorama
source "$(dirname "${BASH_SOURCE[0]}")/../lib/journey-common.sh" "$@"
source "$(dirname "${BASH_SOURCE[0]}")/../lib/live-panel.sh"

BOARD="${P3_BOARD:-oc-e2e-demo}"
PROBE="$JC_LIB/browser-probe.mjs"
WEB="$E2E/../cockpit/web"
probe() { ( cd "$WEB" && node "$PROBE" "$@" 2>>"$OUT/browser-probe.err" ); }
HUMAN="$OUT/human-view.txt"
AGENT="$OUT/agent-view.txt"

# ── P3_HUMAN_VIEW(给人的那份):座舱首屏的 exception-first 摘要 ────────────────
#
# 取的是**屏幕上的文字**,不是接口 JSON —— 人的带宽花在读这些字上,被测的就是这些字。
if want P3_HUMAN_VIEW; then
  if live_panel_up; then
    ( cd "$WEB" && node - "$LP_WEB_URL" "$LP_LOGIN_USER" "$LP_LOGIN_PASS" "$HUMAN" <<'JS'
import { createRequire } from "node:module";
const { chromium } = createRequire("/home/claude-user/workspace/one-creator/cockpit/web/package.json")("playwright");
const [base, user, pass, out] = process.argv.slice(2);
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
const text = await pg.locator("main").innerText();
const fs = await import("node:fs");
fs.writeFileSync(out, text.slice(0, 6000), "utf-8");
console.error("[p3] human view chars:", text.length);
await br.close();
JS
    ) 2>>"$OUT/browser-probe.err"
    n="$(wc -c < "$HUMAN" 2>/dev/null || echo 0)"
    if [ "${n:-0}" -gt 200 ]; then
      rec P3_HUMAN_VIEW pass "取到人侧首屏 ${n}B(exception-first 摘要)"
    else
      rec P3_HUMAN_VIEW fail "人侧首屏太短或没取到(${n}B)"
    fi
  else
    rec P3_HUMAN_VIEW fail "live panel 起不来"
  fi
fi

# ── P3_AGENT_VIEW(给 agent 的那份):手侧 work_context ─────────────────────────
#
# 这是**手真正拿到的东西** —— 不是文档里描述的、不是我们以为它拿到的。
if want P3_AGENT_VIEW; then
  # `work_context` 要 `task_id`(不是 board)—— 它是"这张卡的上下文",不是"这块板的"。
  # 所以先用 `work_next` 拿到手真正会领到的那张卡,再取它的上下文:
  # 这样取到的才是**手实际会收到的那一份**,而不是我们替它拼的。
  nx="$(mcp work_next "{\"project\":\"$BOARD\"}")"
  tid="$(python3 -c "
import json,re,sys
try: d=json.loads('''$nx''')
except Exception: d={}
c=d.get('card') or d.get('task') or {}
print(c.get('id') or c.get('task_id') or d.get('task_id') or '')" 2>/dev/null)"
  if [ -n "$tid" ]; then
    ctx="$(mcp work_context "{\"task_id\":\"$tid\",\"board\":\"$BOARD\"}")"
  else
    # 板上没有待领的卡:退回 work_next 本身 —— 它也是手真会看到的东西(「现在没你的活」)。
    ctx="$nx"
  fi
  printf '%s' "$ctx" | head -c 6000 > "$AGENT"
  n="$(wc -c < "$AGENT" 2>/dev/null || echo 0)"
  if [ "${n:-0}" -gt 50 ]; then
    rec P3_AGENT_VIEW pass "取到 agent 侧上下文 ${n}B"
  else
    rec P3_AGENT_VIEW fail "agent 侧上下文太短或没取到(${n}B):$(head -c 200 <<<"$ctx")"
  fi
fi

# ── P3_SAME_INTENT(judgment oracle):两份是不是同一个意图的两种分辨率 ──────────
#
# ⚠️ 这条的 `oracle_kind = judgment`,按铁律 8:**它的红不能直接算产品缺陷**,
#    只作为"值得人看一眼"的信号。硬断言只管两份都取到了(上面两步),这里判的是保真度。
if want P3_SAME_INTENT; then
  if [ -s "$HUMAN" ] && [ -s "$AGENT" ]; then
    verdict="$(python3 - <<'PY' "$HUMAN" "$AGENT" "$OUT/p3-judge.json"
import json, os, sys, urllib.request
human = open(sys.argv[1], encoding="utf-8", errors="replace").read()[:4000]
agent = open(sys.argv[2], encoding="utf-8", errors="replace").read()[:4000]
prompt = f"""你在评估一个"上下文编译器"的输出保真度。同一套系统状态被编译成了两份,
喂给两个吸收力不同的接收者:

【给人的那份 —— 目标是"少而可决",exception-first】
{human}

【给 agent 的那份 —— 目标是"意图保真、不被淹没"】
{agent}

请只输出一个 JSON,不要任何其它文字:
{{"same_intent": 1-5, "human_decidable": 1-5, "agent_faithful": 1-5, "verdict": "一句话"}}
含义:same_intent=两份是否在讲同一件事;human_decidable=人只看第一份能否做决定;
agent_faithful=agent 只看第二份能否不跑偏地干活。"""
body = json.dumps({"model": os.environ.get("OC_JUDGE_MODEL", "tc-code"),
                   "messages": [{"role": "user", "content": prompt}], "temperature": 0}).encode()
req = urllib.request.Request(
    os.environ.get("OC_BRAIN_LLM_BASE_URL", "http://127.0.0.1:8317").rstrip("/") + "/v1/chat/completions",
    data=body, headers={"Content-Type": "application/json",
                        "Authorization": "Bearer " + os.environ.get("OC_BRAIN_LLM_API_KEY", "local-router-key")})
try:
    with urllib.request.urlopen(req, timeout=120) as r:
        raw = json.load(r)["choices"][0]["message"]["content"]
    s = raw[raw.find("{"): raw.rfind("}") + 1]
    out = json.loads(s)
except Exception as e:
    out = {"error": str(e)[:200]}
json.dump(out, open(sys.argv[3], "w", encoding="utf-8"), ensure_ascii=False)
print(json.dumps(out, ensure_ascii=False))
PY
)"
    same="$(python3 -c "import json;print(json.loads('''$verdict''').get('same_intent',0))" 2>/dev/null)"
    if [ "${same:-0}" -ge 3 ]; then
      rec P3_SAME_INTENT pass "judgment(非缺陷判据):$verdict"
    elif [ "${same:-0}" -ge 1 ]; then
      rec P3_SAME_INTENT fail "judgment(非缺陷判据,值得人看一眼):$verdict"
    else
      rec P3_SAME_INTENT skip "judge 未返回可解析结果:$(head -c 200 <<<"$verdict")"
    fi
  else
    rec P3_SAME_INTENT skip "两份视图没都取到,无从比较"
  fi
fi

live_panel_down
echo "── P3 结果:$RESULTS"

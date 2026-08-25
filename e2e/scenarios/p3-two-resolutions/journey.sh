#!/usr/bin/env bash
# ⚠ MIGRATING (2026-08-25): MCP tool names updated to Contexture gateway model.
# Old: recall_board/kanban_*/work_next → New: work-execution/*/workitem/* via contexture_invoke.
# This scenario is operator-driven (COCKPIT/live); auto-runnable steps verified in e2e/cases/.
# P3 journey — 两种分辨率(直接测使命本身)。
#
# docs/design/README.md 的第一性:同一份上下文要同时喂给两个吸收力有限的接收者,**两种分辨率**——
#   · **人**:带宽固定,要"少" —— 压到 exception-first、一眼可决;
#   · **agent**:给太多会被淹没、捞不到核心意图,给太少会跑偏 —— 要**意图保真**。
#
# ## ⚠️ 第一版比错了对象(2026-08-05 修正,别再改回去)
#
# 第一版拿**座舱整个首屏**比 `work_next` 的返回,然后问 judge「这俩是同一个意图吗」,
# 连续三轮都判 2 分。**但那个分数没有信息量** —— 两边回答的本来就是不同问题:
#
#     座舱首屏   →「**什么需要你决定**」(阻塞卡、体检红)
#     work_next  →「**有什么活等我干**」(awaiting/ready)
#
# 阻塞的卡按定义就不在"能领的活"里,所以两份对不上是**正常的**,不是产品有问题。
# 拿它当"意图不保真"的证据,是拿测试设计的缺陷去冤枉系统。
#
# 修正后比的是**同一张卡的两种呈现**:
#
#     人侧   → 座舱消息里**关于这张卡**的那一条(带处置链接)
#     agent 侧 → `work_context(task_id)` —— 手真正领到这张卡时拿到的那份
#
# 同一个主题、两个接收者 —— 这才是"两种分辨率"该有的对比。
# **取不到这样一张卡就 skip**,绝不退回到"随便找两份来比"(那一退就把对比的意义退没了)。
set -uo pipefail
SCEN=p3
JC_BUCKET=panorama
source "$(dirname "${BASH_SOURCE[0]}")/../lib/journey-common.sh" "$@"
source "$(dirname "${BASH_SOURCE[0]}")/../lib/live-panel.sh"

PROBE="$JC_LIB/browser-probe.mjs"
WEB="$E2E/../cockpit/web"
probe() { ( cd "$WEB" && node "$PROBE" "$@" 2>>"$OUT/browser-probe.err" ); }
HUMAN="$OUT/human-view.txt"
AGENT="$OUT/agent-view.txt"
SUBJECT="$OUT/subject.txt"      # 被比较的那张卡:<board> <task_id>

# ── P3_PICK:挑一张**两侧都会谈到**的卡 ───────────────────────────────────────
#
# 判据是"人侧确实在说它":直接看**屏幕**上哪条消息引用了 `kanban://<board>/<card>`。
# 这样才保证人侧那一段存在 —— 否则后面比的是"人侧的空白"对"agent 的细节"。
if want P3_PICK; then
  # ⚠️ 从**屏幕**取,不从大脑快照取:`messages` 是 **panel 侧合成的** ——
  #    大脑快照里压根没有这个键(它只有 decision_queue / health / focus)。
  #    去大脑找会永远找不到,然后把"没有两侧都谈的主题"误报成"系统没消息"。
  if live_panel_up; then
    picked="$(probe --base "$LP_WEB_URL" --user "$LP_LOGIN_USER" --pass "$LP_LOGIN_PASS" \
                --probe message-cards)"
    pick="$(printf %s "$picked" | python3 -c "
import json,sys
try: d=json.loads(sys.stdin.read(), strict=False)
except Exception: d={}
c=(d.get('cards') or [{}])[0]
print((str(c.get('board') or '')+' '+str(c.get('card') or '')).strip())" 2>/dev/null)"
    if [ -n "$pick" ] && [ "${#pick}" -gt 3 ]; then
      printf '%s\n' "$pick" > "$SUBJECT"
      rec P3_PICK pass "选定被比较的卡:$pick(人侧屏幕上确实点名了它)"
    else
      rec P3_PICK skip "屏幕消息里没有点名任何卡 —— 没有两侧都谈的主题,不硬凑"
    fi
  else
    rec P3_PICK fail "live panel 起不来"
  fi
fi

# ⚠️ 别写成 `read ... || { 清空 }` —— 文件没有结尾换行时 `read` **返回非零但已赋值**,
#    那个 `||` 分支会把刚读到的值又清掉,于是后面全 skip(第一版就这么栽的)。
P3_BOARD=""; P3_CARD=""
if [ -s "$SUBJECT" ]; then
  read -r P3_BOARD P3_CARD < "$SUBJECT" || true
fi

# ── P3_HUMAN_VIEW:屏幕上**关于这张卡**的那一段 ───────────────────────────────
if want P3_HUMAN_VIEW; then
  if [ -z "$P3_CARD" ]; then
    rec P3_HUMAN_VIEW skip "没有选定的卡(P3_PICK 未跑或 skip)"
  elif live_panel_up; then
    out="$(probe --base "$LP_WEB_URL" --user "$LP_LOGIN_USER" --pass "$LP_LOGIN_PASS" \
             --probe card --card "$P3_CARD")"
    python3 - "$out" "$HUMAN" <<'PY'
import json, sys
try:
    d = json.loads(sys.argv[1], strict=False)
except Exception:
    d = {}
open(sys.argv[2], "w", encoding="utf-8").write(d.get("text") or "")
PY
    n="$(wc -c < "$HUMAN" 2>/dev/null || echo 0)"
    if [ "${n:-0}" -gt 40 ]; then
      rec P3_HUMAN_VIEW pass "取到人侧关于 $P3_CARD 的那一条(${n}B)"
    else
      rec P3_HUMAN_VIEW fail "屏幕上找不到关于 $P3_CARD 的消息(${n}B)· $(head -c 200 <<<"$out")"
    fi
  else
    rec P3_HUMAN_VIEW fail "live panel 起不来"
  fi
fi

# ── P3_AGENT_VIEW:手真正领到这张卡时拿到的那份 ───────────────────────────────
if want P3_AGENT_VIEW; then
  if [ -z "$P3_CARD" ]; then
    rec P3_AGENT_VIEW skip "没有选定的卡"
  else
    ctx="$(mcp work_context "{\"task_id\":\"$P3_CARD\",\"board\":\"$P3_BOARD\"}")"
    printf '%s' "$ctx" | head -c 6000 > "$AGENT"
    n="$(wc -c < "$AGENT" 2>/dev/null || echo 0)"
    if [ "${n:-0}" -gt 80 ] && ! grep -q '"error"' "$AGENT"; then
      rec P3_AGENT_VIEW pass "取到 agent 侧 $P3_CARD 的上下文(${n}B)"
    else
      rec P3_AGENT_VIEW fail "agent 侧取不到该卡上下文:$(head -c 200 <<<"$ctx")"
    fi
  fi
fi

# ── P3_SAME_INTENT(judgment oracle):同一张卡的两份,是不是同一个意图 ──────────
#
# ⚠️ `oracle_kind = judgment`,按铁律 8:**它的红不能直接算产品缺陷**,
#    只作为"值得人看一眼"的信号。硬断言只管两份都取到了(上面两步)。
if want P3_SAME_INTENT; then
  if [ -s "$HUMAN" ] && [ -s "$AGENT" ]; then
    verdict="$(python3 - <<'PY' "$HUMAN" "$AGENT" "$OUT/p3-judge.json" "${P3_CARD:-?}"
import json, os, sys, urllib.request
human = open(sys.argv[1], encoding="utf-8", errors="replace").read()[:4000]
agent = open(sys.argv[2], encoding="utf-8", errors="replace").read()[:4000]
card = sys.argv[4]
prompt = f"""下面是**同一张看板卡({card})**在一个系统里的两种呈现。这个系统的设计目标是:
同一份状态,按接收者编译成两种分辨率 —— 给人的要"少而可决",给 agent 的要"意图保真、不被淹没"。

【人在屏幕上看到的那一条 —— 目标:一眼知道要不要处理、怎么处理】
{human}

【agent 领到这张卡时拿到的上下文 —— 目标:不跑偏地把它干完】
{agent}

注意:两份**详略本就不同**,这是设计意图,不是缺陷。要判的是**意图是否一致**:
它们说的是不是同一张卡的同一件事、有没有互相矛盾、各自的接收者是否足够行动。

只输出一个 JSON,不要任何其它文字:
{{"same_subject": 1-5, "human_decidable": 1-5, "agent_faithful": 1-5, "contradiction": true/false, "verdict": "一句话"}}
含义:same_subject=两份是否在讲同一件事;human_decidable=人只看第一份能否决定要不要处理;
agent_faithful=agent 只看第二份能否不跑偏地干活;contradiction=两份是否有互相矛盾之处。"""
body = json.dumps({"model": os.environ.get("OC_JUDGE_MODEL", "tc-code"),
                   "messages": [{"role": "user", "content": prompt}], "temperature": 0}).encode()
req = urllib.request.Request(
    os.environ.get("OC_BRAIN_LLM_BASE_URL", "http://127.0.0.1:8317").rstrip("/") + "/v1/chat/completions",
    data=body, headers={"Content-Type": "application/json",
                        "Authorization": "Bearer " + os.environ.get("OC_BRAIN_LLM_API_KEY", "local-router-key")})
try:
    with urllib.request.urlopen(req, timeout=120) as r:
        raw = r.read().decode("utf-8", "replace")
    out = json.loads(json.loads(raw)["choices"][0]["message"]["content"]
                     [json.loads(raw)["choices"][0]["message"]["content"].find("{"):
                      json.loads(raw)["choices"][0]["message"]["content"].rfind("}") + 1])
except Exception as e:
    out = {"error": str(e)[:200]}
json.dump(out, open(sys.argv[3], "w", encoding="utf-8"), ensure_ascii=False)
print(json.dumps(out, ensure_ascii=False))
PY
)"
    same="$(python3 -c "import json;print(json.loads('''$verdict''').get('same_subject',0))" 2>/dev/null)"
    contra="$(python3 -c "import json;print(json.loads('''$verdict''').get('contradiction'))" 2>/dev/null)"
    if [ "$contra" = "True" ]; then
      rec P3_SAME_INTENT fail "judgment:两份**互相矛盾** —— 这条最值得人看一眼 · $verdict"
    elif [ "${same:-0}" -ge 3 ]; then
      rec P3_SAME_INTENT pass "judgment(非缺陷判据):$verdict"
    elif [ "${same:-0}" -ge 1 ]; then
      rec P3_SAME_INTENT fail "judgment(非缺陷判据,值得人看一眼):$verdict"
    else
      rec P3_SAME_INTENT skip "judge 未返回可解析结果:$(head -c 200 <<<"$verdict")"
    fi
  else
    rec P3_SAME_INTENT skip "两份没都取到,无从比较(不硬凑)"
  fi
fi

live_panel_down
echo "── P3 结果:$RESULTS"

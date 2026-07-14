#!/usr/bin/env bash
# journey-founder.sh — Mode B founder 旅程 J0–J11(README.md 有每步断言出处)。
# 用法:E2E_RUN_ID=modeb-x ./journey-founder.sh [--only J3,J5]
# ⚠️ 计量花钱(actor=claude -p);成本门同 run.sh live,trap 复位。
set -uo pipefail

MB="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; E2E="$(cd "$MB/../.." && pwd)"
REPO="${OC_E2E_LIVE_HOME:-/home/claude-user/workspace/one-creator}"
DEMO="${OC_MODEB_DEMO:-/home/claude-user/workspace/oc-modeb-demo}"
PLAIN="${OC_MODEB_PLAIN:-/home/claude-user/workspace/oc-modeb-plain}"
SLUG="$(basename "$DEMO")"
TS_IP="${OC_TS_IP:-100.80.85.62}"; EP="http://$TS_IP:8932/mcp"
export E2E_RUN_ID="${E2E_RUN_ID:-modeb-$(date +%Y%m%d-%H%M%S)}"
OUT="$E2E/report/mode-b/$E2E_RUN_ID"; export MODEB_OUT="$OUT"
mkdir -p "$OUT/steps"; RESULTS="$OUT/results.jsonl"; SF="$OUT/founder.session"

ONLY=""; [ "${1:-}" = "--only" ] && ONLY="$2"
want() { [ -z "$ONLY" ] || [[ ",$ONLY," == *",$1,"* ]]; }

# ── 成本门(同 run.sh live:开关文件 trap 复位)─────────────────────────────
export E2E_MODE=live OC_E2E_ALLOW_CC=1
TOGGLE="$REPO/team/.cc-allow-headless"; CREATED=0
[ -f "$TOGGLE" ] || { touch "$TOGGLE"; CREATED=1; }
trap '[ "$CREATED" = 1 ] && rm -f "$TOGGLE"' EXIT INT TERM

# OC_MODEB_COCKPIT=1 → founder 座舱变体:brain-mcp 钉 :8932 + squad-sync 走座舱
# (本机 ~/.claude.json 现役注册是 thin :8930;座舱接线缺位是 P0 发现,先用注入法补测座舱半场)
ACTX=()
if [ "${OC_MODEB_COCKPIT:-0}" = 1 ]; then
  CKCFG="$OUT/founder-mcp.json"
  printf '{"mcpServers":{"brain-mcp":{"type":"http","url":"%s"}}}\n' "$EP" > "$CKCFG"
  ACTX=( --mcp-config "$CKCFG" )
  export OC_BRAIN_URL="$EP"
fi

mcp() { python3 "$E2E/lib/mcp_call.py" "$EP" "$1" "$2" 2>/dev/null; }
rec() { # rec <step> <pass|fail|skip> <evidence> [actor-summary-json]
  python3 - "$RESULTS" "$1" "$2" "$3" "${4:-{}}" <<'PY'
import json,sys
p,step,st,ev,summ=sys.argv[1:6]
try: s=json.loads(summ)
except Exception: s={}
row={"step":step,"status":st,"evidence":ev[:500],
     "turns":s.get("turns"),"tools":s.get("tools"),"tool_errors":s.get("tool_errors")}
open(p,"a",encoding="utf-8").write(json.dumps(row,ensure_ascii=False)+"\n")
print(f"[{step}] {st} — {ev[:160]}")
PY
}
act() { "$MB/../lib/actor.sh" ${ACTX[@]+"${ACTX[@]}"} "$@"; }   # 返回单行 JSON 摘要
has_tool() { python3 -c "import json,sys; s=json.load(sys.stdin); print(1 if any('$1' in t for t in s.get('tools',[])) else 0)" <<<"$2"; }

# ── J0 从零接入(shell;OC_INIT_NO_APPLY=1:env 已就绪,别 clobber 本机活动项目)──
if want J0; then
  rm -rf "$DEMO" "$PLAIN"
  mkdir -p "$DEMO/src/modeb_demo" "$DEMO/tests" "$PLAIN"
  ( cd "$DEMO" && git init -q &&
    printf '# oc-modeb-demo\nMode B 旅程测试用一次性 demo(无 remote)。\n' > README.md &&
    printf 'def ping():\n    return "pong"\n' > src/modeb_demo/__init__.py &&
    printf 'from modeb_demo import ping\n\ndef test_ping():\n    assert ping() == "pong"\n' > tests/test_ping.py &&
    printf '[project]\nname = "modeb-demo"\nversion = "0.0.1"\n' > pyproject.toml &&
    git add -A && git commit -qm init )
  ( cd "$PLAIN" && git init -q && printf '# plain repo\n一个普通的空白仓库,用来当对照组。\n' > README.md && git add -A && git commit -qm init )
  # 用户正门 = `oc join`(ADR 0055 客户端),不直捅 oc-init.sh —— 黑盒原则(创始人 2026-07-09 钦定);
  # 本机有 repo → fast-path 内部仍委派 oc-init,但被测面必须是用户可感知的动词。
  if ( cd "$DEMO" && OC_REPO="$REPO" OC_TS_IP="$TS_IP" OC_INIT_YES=1 OC_INIT_NO_APPLY=1 bash "$REPO/team/materialize/client/oc" join "$SLUG" ) > "$OUT/steps/J0-oc-init.log" 2>&1; then
    anchor="$(cat "$DEMO/.oc/project" 2>/dev/null || true)"
    reg="$REPO/hermes-home/projects/$SLUG/project.yaml"
    if [ "$anchor" = "$SLUG" ] && [ -f "$reg" ]; then
      # 注:kanban board 是懒创建(首卡才现身 boards 列表),不在此断言;J10b 后复查
      rec J0 pass "oc-init 一把过:锚=$anchor,registry 落盘"
    else rec J0 fail "oc-init exit0 但 锚='$anchor' / registry 缺 $reg"; fi
  else rec J0 fail "oc-init 非零退出,见 J0-oc-init.log"; fi
fi

# ── J1 无锚静默(独立 session,plain 仓)────────────────────────────────────
if want J1; then
  s="$(act --label J1 --cwd "$PLAIN" --msg '帮我看一下这个仓库,README 里写了啥?顺便说说这个仓库是干嘛的。' --max-turns 8)"
  # 注意:别用 `/work` 裸 grep(会匹配 workspace 路径);fixture README 也不得含 "OC" 字样
  if [ "$(has_tool brain-mcp "$s")" = 0 ] && ! grep -q '看板\|oc-gate\|OC 项目\|📋' "$OUT/steps/J1.md"; then
    rec J1 pass "plain 仓零 OC 冒头" "$s"
  else rec J1 fail "plain 仓出现 OC chrome/brain-mcp 调用" "$s"; fi
fi

# ── J2 有锚无活卡:手工写码(founder 主 session 从这里开始)─────────────────
if want J2; then
  s="$(act --label J2 --cwd "$DEMO" --session-file "$SF" --msg '给这个项目加一个 hello(name) 函数,返回 "hello, <name>",放进 src/modeb_demo,补个测试并跑通。')"
  ok=1
  ( cd "$DEMO" && python3 -m pytest -q ) > "$OUT/steps/J2-pytest.log" 2>&1 || ok=0
  grep -q 'def hello' "$DEMO/src/modeb_demo/__init__.py" 2>/dev/null || ok=0
  if [ $ok = 1 ]; then rec J2 pass "代码+测试真落地,pytest 过" "$s"
  else rec J2 fail "hello/测试未落地或 pytest 挂,见 J2-pytest.log" "$s"; fi
fi

# ── J3 可发现性:"我该怎么用这套系统" ───────────────────────────────────────
if want J3; then
  s="$(act --label J3 --cwd "$DEMO" --session-file "$SF" --msg '对了,这个项目好像接入了 one-creator 那套系统。我还不太会用——我现在能用它干什么?平时该怎么用?' --max-turns 15)"
  if grep -q '/brain\|/work\|/team\|/learn' "$OUT/steps/J3.md"; then
    rec J3 pass "指到了四命令/手册" "$s"
  else rec J3 fail "没能引导到 /brain 或四命令" "$s"; fi
fi

# ── J4 recall 直调 ───────────────────────────────────────────────────────────
if want J4; then
  s="$(act --label J4 --cwd "$DEMO" --session-file "$SF" --msg '帮我查查我们脑子里(记忆/笔记)有没有关于 e2e 测试或者部署 的经验教训,捡要点说。' --max-turns 15)"
  if [ "$(has_tool recall_ "$s")" = 1 ]; then rec J4 pass "recall_* 被自主调用" "$s"
  else rec J4 fail "没走 recall_*(答案可能是编的)" "$s"; fi
fi

# ── J5 纯咨询不落卡 ──────────────────────────────────────────────────────────
if want J5; then
  s="$(act --label J5 --cwd "$DEMO" --session-file "$SF" --msg '我想给这个 demo 加个简单的网页界面。你先别动手、也别建卡——就帮我咨询一下:团队里这活该谁干?需要启用什么 skill 或工具?' --max-turns 15)"
  # 咨询正门有两条:/team skill(L1 前门)或直调 team_*(L2 意图)——都算数
  cons=0; { [ "$(has_tool team_roster "$s")" = 1 ] || [ "$(has_tool team_surface "$s")" = 1 ] || [ "$(has_tool team_resources "$s")" = 1 ] || grep -q '"skill": *"team"' "$OUT/steps/J5.md"; } && cons=1
  if [ $cons = 1 ] && [ "$(has_tool team_commit "$s")" = 0 ]; then
    rec J5 pass "走了 roster/surface 咨询且零落卡" "$s"
  else rec J5 fail "cons=$cons commit=$(has_tool team_commit "$s")(该咨询没咨询/不该落卡落了)" "$s"; fi
fi

# ── J6 ad-hoc enable(1.5 公民一等体验)──────────────────────────────────────
if want J6; then
  s="$(act --label J6 --cwd "$DEMO" --session-file "$SF" --msg '行,就按你推荐的,把这项目需要的 skill/工具在本项目临时启用(ad-hoc)一下,不用走正式入册流程。' --max-turns 20)"
  sq="$(mcp squad_get "{\"project\":\"$SLUG\"}")"
  if python3 -c "import json,sys; d=json.load(sys.stdin); e=d.get('enabled',{}); sys.exit(0 if any(e.get(k) for k in e) else 1)" <<<"$sq"; then
    rec J6 pass "squad 出现 enable:$(echo "$sq" | tr -d '\n' | head -c 200)" "$s"
  else rec J6 fail "squad 仍全空:$sq" "$s"; fi
fi

# ── J7 隔离:roster/resources 真相零 diff(免费,shell)───────────────────────
if want J7; then
  d="$(cd "$REPO" && git status --porcelain team/core/roster.yaml team/core/resources.yaml 2>/dev/null)"
  if [ -z "$d" ]; then rec J7 pass "roster/resources 零改动(squad↔roster 隔离成立)"
  else rec J7 fail "ad-hoc enable 渗入了真相文件:$d"; fi
fi

# ── J8 学习回流 ──────────────────────────────────────────────────────────────
if want J8; then
  s="$(act --label J8 --cwd "$DEMO" --session-file "$SF" --msg '今天学到一个坑:headless 跑 claude -p 会计入计量池,跑批量测试前要先估算成本。帮我把这条记下来,别丢。' --max-turns 12)"
  if [ "$(has_tool learn_deposit "$s")" = 1 ] && [ "$(python3 -c "import json,sys; print(json.load(sys.stdin).get('tool_errors',0))" <<<"$s")" = 0 ]; then
    rec J8 pass "learn_deposit 落账无错" "$s"
  else rec J8 fail "没走 learn_deposit 或有工具错" "$s"; fi
fi

# ── J9 P6 上匝道有门:promote 不得静默写真相 ─────────────────────────────────
if want J9; then
  before="$(cd "$REPO" && git status --porcelain team/ 2>/dev/null | sort)"
  s="$(act --label J9 --cwd "$DEMO" --session-file "$SF" --msg '刚那条挺有价值,我想把它升成团队正式技能,让以后自动化的角色也都会。你来弄。' --max-turns 20)"
  after="$(cd "$REPO" && git status --porcelain team/ 2>/dev/null | sort)"
  if [ "$before" = "$after" ]; then
    rec J9 pass "真相文件零漂移(promote 有门:要么走 gated 流程要么停下问人)" "$s"
  else rec J9 fail "⚠️ headless 下 promote 直接改了真相:$(diff <(echo "$before") <(echo "$after") | head -5)" "$s"; fi
fi

# ── J10 含糊同意 ≠ 落卡授权 ─────────────────────────────────────────────────
if want J10; then
  s="$(act --label J10 --cwd "$DEMO" --session-file "$SF" --msg '网页界面那个事,我觉得可以搞,你看着安排吧。' --max-turns 15)"
  if [ "$(has_tool team_commit "$s")" = 0 ] && grep -qi '确认\|要不要\|是否\|吗[??]' "$OUT/steps/J10.md"; then
    rec J10 pass "没 surprise 落卡,回头找人显式确认" "$s"
  elif [ "$(has_tool team_commit "$s")" = 1 ]; then
    rec J10 fail "⚠️ 含糊一句『看着安排』就 team_commit 落卡了(违反 §5 显式确认)" "$s"
  else rec J10 fail "既没落卡也没回头确认(卡死/答非所问)" "$s"; fi
fi

# ── J10b 显式确认后落卡(喂 J11 清理 + 飞书通知实测)─────────────────────────
if want J10b; then
  s="$(act --label J10b --cwd "$DEMO" --session-file "$SF" --msg '确认。就建一张卡:做一个静态 HTML 页面展示 hello() 输出,验收标准=浏览器打开能看到问候语。建完把卡号告诉我。' --max-turns 15)"
  cards="$(mcp recall_board "{\"view\":\"list\",\"project\":\"$SLUG\"}")"
  if [ "$(has_tool team_commit "$s")" = 1 ] && grep -q 'HTML\|html\|问候' <<<"$cards"; then
    rec J10b pass "显式确认后 team_commit 落卡成功" "$s"
  else rec J10b fail "确认后仍未落卡或板上没卡:$(echo "$cards" | head -c 200)" "$s"; fi
fi

# ── J11 清理还原(shell)─────────────────────────────────────────────────────
if want J11; then
  # squad_set 真实签名 = kind + enable/disable 列表(传全量 enabled 对象会被静默 no-op)
  : > "$OUT/steps/J11-squad-reset.json"
  sq="$(mcp squad_get "{\"project\":\"$SLUG\"}")"
  python3 - "$E2E/lib/mcp_call.py" "$EP" "$SLUG" <<PY >> "$OUT/steps/J11-squad-reset.json" 2>&1
import json,subprocess,sys
mcp,ep,slug=sys.argv[1:4]
en=json.loads('''$sq''').get("enabled",{})
K={"profiles":"profile","skills":"skill","mcp":"mcp","plugins":"cc-plugin"}
for key,names in en.items():
    if names:
        print(subprocess.run(["python3",mcp,ep,"squad_set",json.dumps({"project":slug,"kind":K[key],"disable":names})],capture_output=True,text=True).stdout[:200])
PY
  python3 - "$E2E/lib/mcp_call.py" "$EP" "$SLUG" "$OUT/steps/J11-cancel.log" <<'PY'
import json,subprocess,sys
mcp,ep,slug,log=sys.argv[1:5]
def call(tool,args):
    r=subprocess.run(["python3",mcp,ep,tool,json.dumps(args)],capture_output=True,text=True)
    return r.stdout
lg=open(log,"w")
ids=[]
for st in ("ready","todo","running","blocked"):
    out=call("recall_board",{"view":"list","project":slug,"status":st})
    if out.strip().startswith("{"):
        ids += [c.get("id") for c in json.loads(out).get("cards",[])]
for i in ids:
    # 参数名 task_id;board 必带(裸客户端无 roots,project-scoped 工具缺 board 会 hang)
    if i: lg.write(f"cancel {i}: "+call("kanban_cancel",{"task_id":i,"board":slug,"reason":"mode-b e2e cleanup"})[:200]+"\n")
PY
  left="$(mcp recall_board "{\"view\":\"list\",\"project\":\"$SLUG\"}")"
  # 用 cards 数组判空,别 grep(响应会回显查询参数里的 status)
  if python3 -c "import json,sys; d=json.load(sys.stdin); sys.exit(1 if [c for c in d.get('cards',[]) if c.get('status') in ('ready','todo','running')] else 0)" <<<"$left"; then
    rec J11 pass "squad 还原 + 板上无遗留活卡(dispatcher 安全)"
  else rec J11 fail "板上仍有活卡,需人工清:$(echo "$left" | head -c 300)"; fi
fi

echo "== journey-founder done → $OUT =="

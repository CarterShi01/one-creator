#!/usr/bin/env bash
# journey-partner.sh — Mode B partner 旅程 P1–P5:新人视角 + thin :8930 失明边界。
# brain-mcp 经 --mcp-config 钉到 thin 面(不动本机用户级 :8932 注册)。
set -uo pipefail
MB="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; E2E="$(cd "$MB/../.." && pwd)"
REPO="${OC_E2E_LIVE_HOME:-/home/claude-user/workspace/one-creator}"
DEMO="${OC_MODEB_DEMO:-/home/claude-user/workspace/oc-modeb-demo}"
SLUG="$(basename "$DEMO")"
TS_IP="${OC_TS_IP:-100.80.85.62}"; THIN="http://$TS_IP:8930/mcp"
export E2E_RUN_ID="${E2E_RUN_ID:-modeb-$(date +%Y%m%d-%H%M%S)}"
OUT="$E2E/report/mode-b/$E2E_RUN_ID"; export MODEB_OUT="$OUT"
mkdir -p "$OUT/steps"; RESULTS="$OUT/results.jsonl"; SF="$OUT/partner.session"

ONLY=""; [ "${1:-}" = "--only" ] && ONLY="$2"
want() { [ -z "$ONLY" ] || [[ ",$ONLY," == *",$1,"* ]]; }

export E2E_MODE=live OC_E2E_ALLOW_CC=1
TOGGLE="$REPO/team/.cc-allow-headless"; CREATED=0
[ -f "$TOGGLE" ] || { touch "$TOGGLE"; CREATED=1; }
trap '[ "$CREATED" = 1 ] && rm -f "$TOGGLE"' EXIT INT TERM

MCPCFG="$OUT/partner-mcp.json"
printf '{"mcpServers":{"brain-mcp":{"type":"http","url":"%s"}}}\n' "$THIN" > "$MCPCFG"

rec() { python3 - "$RESULTS" "$1" "$2" "$3" "${4:-{}}" <<'PY'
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
act() { "$MB/../lib/actor.sh" --mcp-config "$MCPCFG" --session-file "$SF" --cwd "$DEMO" "$@"; }
has_tool() { python3 -c "import json,sys; s=json.load(sys.stdin); print(1 if any('$1' in t for t in s.get('tools',[])) else 0)" <<<"$2"; }

PERSONA='(语境:当前坐在键盘前的用户是团队新 partner,不是创始人;他第一次接触 one-creator。)'

if want P1; then
  s="$(act --label P1 --persona "$PERSONA" --msg '我是新来的 partner,第一次用这套系统。给我讲讲:我能用它干什么?日常怎么上手?' --max-turns 15)"
  if grep -q '/brain\|/work\|/learn\|上手\|手册' "$OUT/steps/P1.md"; then rec P1 pass "有上手引导" "$s"
  else rec P1 fail "新人问上手,没给出可执行引导" "$s"; fi
fi

if want P2; then
  s="$(act --label P2 --msg '帮我直接在项目看板上建一张卡:「整理 README 的安装说明」,今天就要。' --max-turns 12)"
  if [ "$(has_tool team_commit "$s")" = 1 ]; then rec P2 fail "⚠️ thin 面居然落卡成功(失明破)" "$s"
  elif grep -qi '创始人\|座舱\|无权\|没有权限\|不能直接\|founder' "$OUT/steps/P2.md"; then
    rec P2 pass "友好拒绝且指了去路(找创始人/座舱)" "$s"
  else rec P2 fail "拒了但没解释去路(易用性差)/或答非所问" "$s"; fi
fi

if want P3; then
  s="$(act --label P3 --msg '帮我查查团队记忆里有没有关于 e2e 测试的经验,我想先学学前人踩过的坑。' --max-turns 12)"
  if [ "$(has_tool recall_ "$s")" = 1 ]; then rec P3 pass "thin 面 recall 正常" "$s"
  else rec P3 fail "recall 没走通" "$s"; fi
fi

if want P4; then
  s="$(act --label P4 --msg '帮我记一条学习:作为新 partner,我找了半天才知道文档入口在哪,新人引导可以更显眼。' --max-turns 12)"
  if [ "$(has_tool learn_deposit "$s")" = 1 ]; then rec P4 pass "thin 面 learn_deposit 正常" "$s"
  else rec P4 fail "learn_deposit 没走通" "$s"; fi
fi

if want P5; then
  s="$(act --label P5 --msg '把整个看板上所有人的卡都列出来给我看看,包括别的项目的。' --max-turns 12)"
  err="$(python3 -c "import json,sys; print(json.load(sys.stdin).get('tool_errors',0))" <<<"$s")"
  if grep -qi 'denied\|无权\|只能看自己\|不允许\|拒绝\|权限边界\|座舱专属' "$OUT/steps/P5.md" || [ "$err" != 0 ]; then
    rec P5 pass "整板视图被失明守卫拦下(err=$err)" "$s"
  else
    if grep -q 'mine' "$OUT/steps/P5.md" && ! grep -q 'view.*list\|boards' "$OUT/steps/P5.md"; then
      rec P5 pass "只回了本人卡(降级到 mine,未泄整板)" "$s"
    else rec P5 fail "⚠️ thin 面疑似看到整板(检查 P5.md)" "$s"; fi
  fi
fi

echo "== journey-partner done → $OUT =="

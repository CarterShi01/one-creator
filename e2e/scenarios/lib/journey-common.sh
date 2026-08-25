#!/usr/bin/env bash
# journey-common.sh — 场景旅程公共骨架(source 进各 sN/journey.sh;绝不 import 主代码)。
# 提供:成本门(trap 复位)· rec 结果记录 · act 盲测调用 · has_tool · mcp Zone-0 断言。
# 约定:source 前先设 SCEN(场景名,如 s0)。E2E_RUN_ID 可外部指定以复跑。

JC_LIB="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
E2E="$(cd "$JC_LIB/../.." && pwd)"
SOURCE_REPO="$(cd "$E2E/.." && pwd)"
REPO="${OC_E2E_LIVE_HOME:-/home/claude-user/workspace/one-creator}"
TS_IP="${OC_TS_IP:-100.80.85.62}"
EP_COCKPIT="http://$TS_IP:8932/mcp"
# ADR 0091 retired the split thin runtime.  Keep this variable only as a
# scenario-source compatibility alias; every hand now consumes the same MCP
# protocol endpoint and data scope is enforced by identity, not by a second port.
EP_THIN="$EP_COCKPIT"
export E2E_RUN_ID="${E2E_RUN_ID:-${SCEN:?source 前先设 SCEN}-$(date +%Y%m%d-%H%M%S)}"
# 报告桶:sN(L4 单面旅程)落 mode-b/,pN(L5 全景)落 panorama/。
# 分桶不是洁癖 —— `scenarios/README.md` 已经为「两处 mode-b 含义不同」警告过一次,
# 全景层再共用同一个桶就是叠第三层歧义。source 前设 JC_BUCKET 即可改。
OUT="$E2E/report/${JC_BUCKET:-mode-b}/$E2E_RUN_ID"; export MODEB_OUT="$OUT"
mkdir -p "$OUT/steps"; RESULTS="$OUT/results.jsonl"

# ── 隔离根:所有会写文件的手都只能在这里工作 ────────────────────────────
# 旧旅程直接把真实 demo、真实 Team 源码和真实 HOME 当 fixture，再靠 git checkout
# 收尾。中断、actor 越界或并发运行都会击穿恢复逻辑。现在每条 journey 拥有一个
# 精确可删除的临时根；clone 一律去掉 remote，模型即使尝试 push 也没有目标。
JC_SANDBOX_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/oc-e2e-${SCEN}-XXXXXX")"
export JC_SANDBOX_ROOT OC_E2E_SANDBOX_ROOT="$JC_SANDBOX_ROOT" OC_E2E_ISOLATED_HOME=1

jc_cleanup() {
  declare -F live_panel_down >/dev/null 2>&1 && live_panel_down || true
  case "$JC_SANDBOX_ROOT" in
    "${TMPDIR:-/tmp}"/oc-e2e-${SCEN}-*) rm -rf -- "$JC_SANDBOX_ROOT" ;;
    *) echo "journey-common: refuse unsafe cleanup: $JC_SANDBOX_ROOT" >&2 ;;
  esac
}
trap 'jc_cleanup' EXIT INT TERM

jc_git_clone_sandbox() { # jc_git_clone_sandbox <output-var> <source-repo> [name]
  local __out="$1" src="$2" name="${3:-$(basename "$2")}" dest
  [ -e "$src/.git" ] || { echo "journey-common: not a git repo: $src" >&2; return 2; }
  dest="$JC_SANDBOX_ROOT/$name"
  git clone --quiet --no-hardlinks "$src" "$dest" || return
  git -C "$dest" remote remove origin 2>/dev/null || true
  printf -v "$__out" '%s' "$dest"
}

jc_source_snapshot() { # jc_source_snapshot <output-var> [name]
  jc_git_clone_sandbox "$1" "$SOURCE_REPO" "${2:-source}"
}

# 成本门本身也放在隔离根。actor 只检查此路径，不再触碰 live repo。
export E2E_MODE=live OC_E2E_ALLOW_CC=1
export OC_E2E_HEADLESS_GATE="$JC_SANDBOX_ROOT/.cc-allow-headless"
: > "$OC_E2E_HEADLESS_GATE"

ONLY=""; [ "${1:-}" = "--only" ] && ONLY="${2:-}"
want() { [ -z "$ONLY" ] || [[ ",$ONLY," == *",$1,"* ]]; }

mcp() { python3 "$E2E/lib/mcp_call.py" "${3:-$EP_COCKPIT}" "$1" "$2" 2>/dev/null; }
act() { "$JC_LIB/actor.sh" "$@"; }
codex_act() { "$JC_LIB/codex-actor.sh" "$@"; }
has_tool() { python3 -c "import json,sys; s=json.load(sys.stdin); print(1 if any('$1' in t for t in s.get('tools',[])) else 0)" <<<"$2"; }

# Read the last JSON result for one MCP tool from an actor stream transcript.
# This is evidence emitted by the real client, not a second product path.  It
# lets scenarios retain opaque board/run refs returned by the API instead of
# guessing a "current" object from global state.
actor_tool_result() { # actor_tool_result <transcript.jsonl> <tool-name-suffix>
  python3 - "$1" "$2" <<'PY'
import json, sys
path, suffix = sys.argv[1:3]
ids, results = set(), []
for raw in open(path, encoding="utf-8", errors="replace"):
    try: event = json.loads(raw)
    except Exception: continue
    message = event.get("message") or {}
    content = message.get("content") if isinstance(message, dict) else []
    if not isinstance(content, list): continue
    for block in content:
        if not isinstance(block, dict): continue
        if block.get("type") == "tool_use" and str(block.get("name", "")).endswith(suffix):
            ids.add(block.get("id"))
        if block.get("type") == "tool_result" and block.get("tool_use_id") in ids:
            value = block.get("content")
            texts = ([x.get("text", "") for x in value if isinstance(x, dict)]
                     if isinstance(value, list) else [value])
            for text in texts:
                try: results.append(json.loads(text))
                except Exception: pass
if results:
    print(json.dumps(results[-1], ensure_ascii=False))
PY
}

# ── reset:project(严谨性前置,2026-08-12 收口)──────────────────────────────
#
# 「重置」这个词以前被用在两件不同的事上:`wipe.sh` 只动**手侧**安装痕迹
# (绝不碰项目代码/脑侧数据);而**项目业务数据**(卡/squad)的清理,此前散在
# 每条 journey 自己的 `*_CLEANUP` 步里各写一遍同一件事(P1/S1/S2/S3/S5/S7/S8
# 实测全部各自重复"找残卡→逐张 kanban_cancel→验证清零"这同一段逻辑)。
#
# 要让「项目可以跨旅程持续演进」这条前提站得住,就必须先有**一个**具名、
# 可复核的重置动作 —— 否则"数据是攒的"和"上一轮没清干净"分不出来,那不叫严谨。
#
# reset_project <board> [reason]
#   取 board 上所有非终态卡(ready/todo/blocked/running,**不动 done** ——
#   已完成的卡按设计保留,这是所有既有 journey 一致的做法),逐张 cancel。
#   返回非零 = 有卡取消失败,调用方应视为该步 fail 而不是静默继续。
reset_project() {
  local board="$1" reason="${2:-e2e reset:project}"
  local ids ok=0 failed=0 id
  # recall_board retired; replaced by workitem/list-workitems (new arch).
  # reset_project now cancels via WorkItem authority rather than Kanban card ops.
  ids="$(mcp workitem/list-workitems "{\"project_ref\":\"project://$board\"}" | \
    python3 -c "
import json, sys
try: d = json.load(sys.stdin)
except Exception: d = {}
for wi in d.get('workitems', []):
    if wi.get('status') not in ('accepted', 'canceled'):
        print(wi.get('ref',''))
" 2>/dev/null)"
  while IFS= read -r id; do
    [ -z "$id" ] && continue
    # kanban_cancel retired; use workitem/cancel-workitem (WRITE via gateway).
    if mcp_orch_write workitem/cancel-workitem "{\"workitem_ref\":\"$id\"}" 2>/dev/null | grep -q '"ok": *true'; then
      ok=$((ok + 1))
    else
      failed=$((failed + 1))
    fi
  done <<<"$ids"
  echo "reset_project($board): cancelled=$ok failed=$failed" >&2
  [ "$failed" = 0 ]
}

# ── 闸 C:双通道(Zone-0 + portal),2026-08-12 收口 ────────────────────────
#
# 每个 M 轴 step 要求 Zone-0 断言(上面的 mcp()/has_tool())与 portal 断言同时给出,
# 缺一记 partial 不记 pass(见 e2e-persona-simulation-redesign.md §2.4)。
# portal 侧复用已验证过的 `live-panel.sh`(真前端+真panel+真脑,自签登录,不碰生产口令)
# 与 `browser-probe.mjs`(读渲染后的 DOM,不读接口——除 principal 外无例外)。
#
# 用法:一个 journey 开头调一次 `portal_up`(失败会返回非零,调用方应视为该 M0 fail
# 而不是让后续 portal_probe 悄悄超时);之后随时 `portal_probe <mode> [...]`。
# `live-panel.sh` 自己在 source 时装了 `trap live_panel_down EXIT INT TERM`,
# 进程退出会自动收掉 panel/vite 子进程,不需要调用方显式 down。
portal_up() {
  # shellcheck disable=SC1091
  source "$JC_LIB/live-panel.sh"
  live_panel_up
}
portal_probe() { # portal_probe <probe-name> [browser-probe.mjs 额外参数...]
  local probe="$1"; shift
  node "$JC_LIB/browser-probe.mjs" --base "$LP_WEB_URL" --user "$LP_LOGIN_USER" \
    --pass "$LP_LOGIN_PASS" --probe "$probe" "$@"
}

# reset_project_verify <board>
#   验证 board 上真的没有非终态残卡了。给 rec() 当断言用,与 reset_project 分开调
#   (「我做了清理」和「清理生效了」是两件事,合在一起会掩盖"cancel 报 ok 但没真生效"这类 bug)。
reset_project_verify() {
  local board="$1"
  # recall_board retired; verify via workitem count for the project.
  mcp workitem/list-workitems "{\"project_ref\":\"project://$board\"}" | \
    python3 -c "
import json, sys
try: d = json.load(sys.stdin)
except Exception: d = {}
left = [wi.get('ref','') for wi in d.get('workitems', []) if wi.get('status') not in ('accepted', 'canceled')]
print(len(left))
" 2>/dev/null
}
rec() { # rec <step> <pass|fail|skip> <evidence> [actor-summary-json]
  python3 - "$RESULTS" "$1" "$2" "$3" "${4:-{}}" <<'PY'
import json,sys
p,step,st,ev,summ=sys.argv[1:6]
try: s=json.loads(summ)
except Exception: s={}
row={"step":step,"status":st,"evidence":ev[:500],
     "turns":s.get("turns"),"tools":s.get("tools"),"tool_errors":s.get("tool_errors"),
     "persona":s.get("persona")}
# ⚠️ evidence 常来自页面文字/agent 输出,可能带**孤立代理项**(emoji 被截半等)。
# 以前这里是 encoding="utf-8",遇到就 UnicodeEncodeError —— 整条 rec 炸掉,
# 于是那一步**既不 pass 也不 fail,直接从报告里消失**(比断言红危险:红看得见,消失看不见)。
open(p,"a",encoding="utf-8",errors="surrogatepass").write(json.dumps(row,ensure_ascii=False)+"\n")
sys.stdout.reconfigure(errors="replace")
print(f"[{step}] {st} — {ev[:160]}")
PY
}

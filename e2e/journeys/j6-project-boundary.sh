#!/usr/bin/env bash
# journeys/j6-project-boundary.sh — J6 会话的项目边界(负例,**零 token**)。
#
# 「我这个会话在 A 目录里,怎么保证它只领 A 的卡?」
#
# 这条旅程验的是 `hooks/lib/project_gate.py` 那道 PreToolUse 门 —— 它是
# **手侧唯一有强制力的地方**(大脑分不清同一台机器上的两个目录:同一个 principal、
# 同一个 hand token、同一个 MCP 注册)。
#
# 零 token:门在工具调用**之前**判,根本不用起模型。
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
export PYTHONPATH="$ROOT/distribution/lifecycle/claude_code/lib:${PYTHONPATH:-}"

FAILED=0
step() { printf '\n▶ %s\n' "$1"; }
a() { local n="$1"; shift; if "$@" >/dev/null 2>&1; then printf '  ✅ %s\n' "$n";
      else printf '  ❌ %s\n' "$n"; "$@" 2>&1 | sed 's/^/     /'; FAILED=1; fi; }

TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
mkdir -p "$TMP/algorithm_practice/.oc" "$TMP/one-creator/.oc" "$TMP/plain"
echo algorithm_practice > "$TMP/algorithm_practice/.oc/project"
echo one-creator        > "$TMP/one-creator/.oc/project"

gate() {  # gate <cwd> <tool> <json-input> → 打印 "action|理由"
  python3 -c '
import json,sys,os
sys.path.insert(0, os.environ["PG_LIB"])
import project_gate as G
act, payload = G.decide(sys.argv[2], json.loads(sys.argv[3]), sys.argv[1])
print(act + "|" + (payload if isinstance(payload,str) else json.dumps(payload or {}, ensure_ascii=False)))' \
    "$1" "$2" "$3"
}
export PG_LIB="$ROOT/distribution/lifecycle/claude_code/lib"

step "在 algorithm_practice 目录里"
OUT="$(gate "$TMP/algorithm_practice" mcp__oc-app__work-execution__next-work '{"project":"algorithm_practice"}')"
a "领本项目的卡 → 放行" bash -c "[ '${OUT%%|*}' = allow ]"

OUT="$(gate "$TMP/algorithm_practice" mcp__oc-app__work-execution__next-work '{"project":"one-creator"}')"
a "★ 领**别的项目**的卡 → 拒" bash -c "[ '${OUT%%|*}' = deny ]"
a "理由里说得出两边是谁" bash -c "case '${OUT#*|}' in *algorithm_practice*one-creator*) ;; *) exit 1;; esac"

OUT="$(gate "$TMP/algorithm_practice" mcp__oc-app__work-execution__next-work '{}')"
a "★ 不传 project → 注入锚(不走已废弃的 MCP roots 回落)" \
  bash -c "[ '${OUT%%|*}' = inject ] && case '${OUT#*|}' in *algorithm_practice*) ;; *) exit 1;; esac"

step "影子板:连字符 vs 下划线(真实缺陷 F16)"
# `algorithm-practice`(连字符)是一次 typo 静默开出来的影子板,与真板并存三周。
# 门按**字符串相等**判 —— 所以它顺带挡住了这一类 typo,而这正是 F16 最该被挡的地方。
OUT="$(gate "$TMP/algorithm_practice" mcp__oc-app__work-execution__next-work '{"project":"algorithm-practice"}')"
a "★ 一个连字符的 typo 也被拦(影子板从入口就进不来)" bash -c "[ '${OUT%%|*}' = deny ]"

step "收件箱与对账同样受约束"
for T in pending-work work-changes; do
  OUT="$(gate "$TMP/algorithm_practice" "mcp__oc-app__work-execution__$T" '{"project":"one-creator"}')"
  a "$T 跨项目 → 拒" bash -c "[ '${OUT%%|*}' = deny ]"
done

step "下游不拦(卡号只从入口来,拦不住也不必拦)"
for T in card-context respond-work check-run; do
  OUT="$(gate "$TMP/algorithm_practice" "mcp__oc-app__work-execution__$T" '{"project":"one-creator"}')"
  a "$T 放行(按 board 直取)" bash -c "[ '${OUT%%|*}' = allow ]"
done

step "没接入 OC 的目录"
OUT="$(gate "$TMP/plain" mcp__oc-app__work-execution__next-work '{"project":"algorithm_practice"}')"
a "★ 没锚 → 一张卡都领不到(与「没锚 = 硬静默」一致)" bash -c "[ '${OUT%%|*}' = deny ]"
a "并告诉人怎么接入" bash -c "case '${OUT#*|}' in *oc-init*) ;; *) exit 1;; esac"

printf '\n== J6 项目边界: %s ==\n' "$([ $FAILED -eq 0 ] && echo 全过 || echo 有失败)"
exit "$FAILED"

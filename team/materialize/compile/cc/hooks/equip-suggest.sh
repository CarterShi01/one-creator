#!/usr/bin/env bash
# UserPromptSubmit hook — 过程中的【能力推荐】(capability-projection 方案 Phase D)。
# 节流注入 standing 指令:若本条需求需要你当前没有的 skill/tool,先 equip.py 推荐并把它并入当前流程。
# 让 CC 自评能力缺口(零额外 LLM 调用,CC 内联判断);默认建议不静默装;不铺平。
# projector 装到 ~/.claude/hooks/oc-equip-suggest.sh。
set -euo pipefail

_OC_GATE="${HOME}/.claude/hooks/lib/oc-gate.py"
if command -v python3 >/dev/null 2>&1 && [ -f "$_OC_GATE" ]; then
  python3 "$_OC_GATE" || exit 0
else
  [ "${OC_SESSION:-}" = "1" ] || exit 0
fi

# 节流:默认每 15 分钟最多注入一次(避免每轮刷屏);OC_EQUIP_SUGGEST_SECS 可调。
THROTTLE="${OC_EQUIP_SUGGEST_SECS:-900}"
STAMP="${TMPDIR:-/tmp}/.oc-equip-suggest.$(id -u)"
now=$(date +%s 2>/dev/null || echo 0)
if [ -f "$STAMP" ]; then
  last=$(cat "$STAMP" 2>/dev/null || echo 0)
  [ $((now - last)) -lt "$THROTTLE" ] && exit 0
fi
echo "$now" > "$STAMP" 2>/dev/null || true

CTX="$(cat <<'EOF'
OC 装备面提醒:若当前需求需要你这只手【还没有】的 skill/tool,别硬撑——先 `equip.py <project> <role|-> "<需求>"` 从本 scope 候选推最小子集,并把它并入当前 `/do` 或 `/next` 的同一条流程里处理。已够用就忽略本提醒。不铺平、不静默装。
EOF
)"

OUT="$(python3 - "$CTX" <<'PY' 2>/dev/null
import json, sys
print(json.dumps({"hookSpecificOutput": {
    "hookEventName": "UserPromptSubmit", "additionalContext": sys.argv[1]}}, ensure_ascii=False))
PY
)"
[ -n "$OUT" ] && printf '%s\n' "$OUT"

#!/usr/bin/env bash
# SessionStart hook — 任务初始化阶段的【能力推荐】(capability-projection 方案 Phase D)。
# 注入 standing 指令:开局若这活需要专门 skill/tool,按本 project scope 主动推荐+问我装(/team equip)。
# 不直接装(默认建议不静默装);scope 决定候选,不铺平。
# projector(project.sh cc --apply)装到 ~/.claude/hooks/oc-equip-init.sh。
set -euo pipefail

# gate-B:board 有活卡才激活(同其它 OC hook);空队列/非 OC 项目静默 = 原生 CC。
_OC_GATE="${HOME}/.claude/hooks/lib/oc-gate.py"
if command -v python3 >/dev/null 2>&1 && [ -f "$_OC_GATE" ]; then
  python3 "$_OC_GATE" || exit 0
else
  [ "${OC_SESSION:-}" = "1" ] || exit 0
fi

CTX="OC 装备面(1.5 公民 skill/tool):开局评估这活要不要专门能力。要的话——用 \`python3 team/scripts/advisor.py equip <project> <role|-> \"<任务>\"\` 按【本 project scope 内候选】推最小子集(宁少勿多、不铺平),把推荐讲给我、我点头才 \`/team equip\` 装(capability_projector --apply,默认建议不静默装)。不需要专门能力就别装。这条只在装备面,不进看板/拆卡。"

OUT="$(python3 - "$CTX" <<'PY' 2>/dev/null
import json, sys
print(json.dumps({"hookSpecificOutput": {
    "hookEventName": "SessionStart", "additionalContext": sys.argv[1]}}, ensure_ascii=False))
PY
)"
[ -n "$OUT" ] && printf '%s\n' "$OUT"

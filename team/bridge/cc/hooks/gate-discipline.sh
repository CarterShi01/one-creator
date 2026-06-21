#!/usr/bin/env bash
# SessionStart hook — 7 硬门 standing 纪律(ADR 0038 P4:硬门提全局)。
# card 收窄壳已从 profile 剥离(profile=纯 spec),故硬门不再靠每个 subagent 的 preamble 兜;
# 改在【手的全局规则】声明,**本地委派 + /work 跑卡两模式都覆盖**。在任何 OC 项目会话开场注入一次。
# projector 装到 ~/.claude/hooks/oc-gate-discipline.sh。
set -euo pipefail

# 闸:任何 OC 项目就激活(OC_GATE_ANY_PROJECT,同 reflux);非 OC 目录静默 = 原生 CC。
_OC_GATE="${HOME}/.claude/hooks/lib/oc-gate.py"
if command -v python3 >/dev/null 2>&1 && [ -f "$_OC_GATE" ]; then
  OC_GATE_ANY_PROJECT=1 python3 "$_OC_GATE" || exit 0
else
  [ "${OC_SESSION:-}" = "1" ] || exit 0
fi

cat <<'JSON'
{
  "hookSpecificOutput": {
    "hookEventName": "SessionStart",
    "additionalContext": "OC 7 硬门(全局纪律,本地委派 + /work 跑卡都适用):碰到 ① push/merge 主干 ② 删数据 ③ 花钱 ④ 对外发送 ⑤ 改凭证 ⑥ 民族语言法务 ⑦ 上线部署/改运行栈 —— **绝不自动执行**,停手交回创始人等 YES(/work 卡则 work_signal sig=blocked)。permission 全放宽=全靠自觉。"
  }
}
JSON

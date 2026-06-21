#!/usr/bin/env bash
# vet.sh — team-ops-lifecycle「vet(第三方安全)」薄 glue(ADR 0025 · ecosystem-glue-plan ⑥)。
# 装一个第三方 skill/plugin/MCP 前,在容器内对其已下载/clone 的目录跑生态安全扫描器。
# 工具按需(未装=给 HITL 安装提示并跳过,不阻断其余);任一扫出 findings → 非零退出 = HITL 门。
# 真相源/选型理由见 docs/design/team-ops-ecosystem-glue-plan.md。
#
# 用法:  vet.sh <已下载的 skill/plugin/MCP 目录> [--kind skill|mcp]
# 工具(deploy 时由创始人 HITL 安装):
#   skill-scanner (cisco-ai-defense, Apache-2.0)  AI 能力专扫:curl|sh/读凭证/外发/prompt-injection
#   mcp-scanner   (cisco-ai-defense, Apache-2.0)  MCP server tool 描述扫(tool-poisoning/注入)
#   gitleaks      (MIT)                            secret 扫描(离线)
#   semgrep       (已在 resources.yaml)            附带代码的 SAST 层
set -uo pipefail

TARGET="${1:-}"; KIND="skill"
[ "${2:-}" = "--kind" ] && KIND="${3:-skill}"
[ -n "$TARGET" ] && [ -d "$TARGET" ] || { echo "用法: vet.sh <目录> [--kind skill|mcp]" >&2; exit 2; }

findings=0; ran=0
hr() { printf -- '— %s\n' "$1"; }
have() { command -v "$1" >/dev/null 2>&1; }

# 1) AI 能力专扫(本节点的核心:扫 skill/plugin/MCP 的 AI 攻击面,非普通代码)
if [ "$KIND" = "mcp" ]; then
  if have mcp-scanner; then
    hr "mcp-scanner (YARA, 免 key)"; ran=1
    mcp-scanner --analyzers yara --format raw "$TARGET" || findings=1
  else echo "⏭  mcp-scanner 未装 → deploy HITL: 'uv tool install mcp-scanner'(cisco-ai-defense)" >&2; fi
else
  if have skill-scanner; then
    hr "skill-scanner (YARA+taint, 免 key)"; ran=1
    skill-scanner scan "$TARGET" --format summary || findings=1
  else echo "⏭  skill-scanner 未装 → deploy HITL: 'uv tool install skill-scanner'(cisco-ai-defense)" >&2; fi
fi

# 2) secret 扫描(离线,通用)
if have gitleaks; then hr "gitleaks (secrets)"; ran=1; gitleaks dir "$TARGET" || findings=1
else echo "⏭  gitleaks 未装 → deploy HITL: 装 gitleaks(MIT)" >&2; fi

# 3) 附带代码的 SAST(semgrep,已在 resources.yaml 注册的 marketplace)
if have semgrep; then hr "semgrep (code SAST)"; ran=1; semgrep --error --quiet "$TARGET" || findings=1
else echo "⏭  semgrep 未装 → deploy HITL: 装 semgrep" >&2; fi

echo "============================================"
if [ "$ran" = 0 ]; then
  echo "⚠ 一个扫描器都没装 —— vet 形同空过。deploy 环境先装上(见上面 HITL 提示),再当真。" >&2
  exit 5
fi
if [ "$findings" != 0 ]; then
  echo "❌ vet 有 findings → 创始人审阅 + HITL 决定是否入库(别静默 install)。" >&2
  exit 1
fi
echo "✓ vet 通过(已跑的扫描器无 findings)。注意:无 findings ≠ 绝对安全(静态扫不尽逻辑)。"

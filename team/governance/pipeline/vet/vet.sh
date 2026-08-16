#!/usr/bin/env bash
# vet.sh — team-ops-lifecycle「vet(第三方安全)」薄 glue(ADR 0025 · ecosystem-glue-plan ⑥)。
# 装一个第三方 skill/plugin/MCP 前,对其已下载/clone 的目录做安全 vet。
#
# 三层,绝不死路(R5):
#   ① 内置启发式扫(零依赖,grep 高信号攻击面 —— curl|sh / base64|sh / 读凭证 / 提权 / 反弹)总能跑;
#   ② 第三方专扫(装了才跑,更强):skill-scanner/mcp-scanner(cisco)· gitleaks · semgrep;
#   ③ 没装第三方 → 输出人工 vet checklist(攻击者视角)+ 启发式结果,让创始人据此 HITL 判断。
# 任一层有命中 → 非零退出 = HITL 门;干净 → exit 0(注:无命中 ≠ 绝对安全)。
# 真相源/选型见 docs/design/team-ops-ecosystem-glue-plan.md。
#
# 用法:  vet.sh <已下载的 skill/plugin/MCP 目录> [--kind skill|mcp]
set -uo pipefail

TARGET="${1:-}"; KIND="skill"
[ "${2:-}" = "--kind" ] && KIND="${3:-skill}"
[ -n "$TARGET" ] && [ -d "$TARGET" ] || { echo "用法: vet.sh <目录> [--kind skill|mcp]" >&2; exit 2; }

findings=0; thirdparty=0
hr() { printf -- '— %s\n' "$1"; }
have() { command -v "$1" >/dev/null 2>&1; }

# ── ① 内置启发式扫(零依赖,总能跑)── 只挑【极少良性】的高信号模式,压低误报。
hr "内置启发式扫(零依赖高信号攻击面)"
PATS='curl[^|]*\|[[:space:]]*(sh|bash)|wget[^|]*\|[[:space:]]*(sh|bash)|base64[[:space:]]+-d.*\|[[:space:]]*(sh|bash)|eval[[:space:]]*\(.*base64|chmod[[:space:]]+(777|\+s)|id_rsa|\.ssh/|\.credentials|/etc/(passwd|shadow)|nc[[:space:]]+-e|/dev/tcp/|bash[[:space:]]+-i'
hits="$(grep -rInE "$PATS" "$TARGET" 2>/dev/null | grep -vE '\.git/|node_modules/' | head -40 || true)"
if [ -n "$hits" ]; then
  echo "$hits"
  echo "⚠ 启发式命中上述高信号模式 —— 逐条人工确认是不是真恶意(可能是构建脚本的良性用法)。"
  findings=1
else
  echo "✓ 启发式无高信号命中(curl|sh / 提权 / 读凭证 / 反弹 等)。"
fi

# ── ② 第三方专扫(装了才跑,更强)──
if [ "$KIND" = "mcp" ]; then
  if have mcp-scanner; then hr "mcp-scanner (YARA)"; thirdparty=1; mcp-scanner --analyzers yara --format raw "$TARGET" || findings=1; fi
else
  if have skill-scanner; then hr "skill-scanner (YARA+taint)"; thirdparty=1; skill-scanner scan "$TARGET" --format summary || findings=1; fi
fi
if have gitleaks; then hr "gitleaks (secrets)"; thirdparty=1; gitleaks dir "$TARGET" || findings=1; fi
if have semgrep; then hr "semgrep (code SAST)"; thirdparty=1; semgrep --error --quiet "$TARGET" || findings=1; fi

echo "============================================"

# ── ③ 没装第三方 → 给人工 vet checklist(不死路)──
if [ "$thirdparty" = 0 ]; then
  cat >&2 <<'CHECKLIST'
ℹ 未装第三方专扫(skill-scanner/mcp-scanner/gitleaks/semgrep)→ 已用内置启发式 + 下面人工 checklist 兜底。
  人工 vet checklist(攻击者视角逐条看源):
    □ 远程代码执行:有没有 curl|sh / wget|sh / pip install 不明源 / 下载即执行?
    □ 凭证窃取:读 ~/.ssh、.credentials、env 里的密钥并外发?
    □ 网络外发:往不明域名 POST 数据 / 反弹 shell?
    □ 权限:要不要 sudo / chmod 777 / 改系统文件?最小权限原则破了吗?
    □ 提示注入(skill/MCP 描述):描述里藏给 agent 的隐藏指令(tool-poisoning)?
    □ 依赖:package.json / requirements 里有没有可疑/抢注包?
  要更强 → deploy 环境装(创始人 HITL):gitleaks(MIT,secret)· skill-scanner/mcp-scanner(cisco,Apache-2.0)· semgrep。
CHECKLIST
fi

if [ "$findings" != 0 ]; then
  echo "❌ vet 有命中 → 创始人审阅 + HITL 决定是否入库(别静默 install)。" >&2
  exit 1
fi
echo "✓ vet 通过(启发式$([ "$thirdparty" = 1 ] && echo "+ 第三方专扫")无命中)。注意:无命中 ≠ 绝对安全(静态扫不尽逻辑)。"

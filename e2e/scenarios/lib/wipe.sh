#!/usr/bin/env bash
# wipe.sh — 把一只手上的 OC 痕迹抹干净,模拟「第一次用」(S0 前置;所有场景测试的公共起点)。
#
# 同时是缺失动词 **`oc leave`/`oc uninstall` 的原型**(产品缺口,Mode B 测试 2026-07-09 发现):
# 用户装得上(curl|sh + join)就该卸得掉;此脚本验证过的语义将来应收编进 oc 客户端。
#
# 只动【手侧物化产物】,绝不碰:用户凭证(~/.claude.json 的登录态)、用户自己的命令/agents、
# 项目代码、脑侧数据(板/registry 归档属脑侧操作,用 --brain-project 显式指定才提示怎么清)。
#
# 用法:
#   wipe.sh --dry-run          看会删什么(默认)
#   wipe.sh --yes              真删(手侧)
#   wipe.sh --yes --project <dir>   顺带清某项目目录的 .oc/(锚+缓存)
# env:OC_CC_HOME(默认 ~/.claude)· CODEX_HOME(默认 ~/.codex)
set -euo pipefail

CC="${OC_CC_HOME:-$HOME/.claude}"
CODEX="${CODEX_HOME:-$HOME/.codex}"
DRY=1; PROJ=""
while [ $# -gt 0 ]; do case "$1" in
  --yes) DRY=0; shift;;
  --dry-run) DRY=1; shift;;
  --project) PROJ="$2"; shift 2;;
  *) echo "unknown arg $1" >&2; exit 64;;
esac; done

# OC 物化清单(与 cc/apply.sh 对齐:只删 OC 自己装的,靠命名前缀/清单文件识别)
OC_COMMANDS=(work.md team.md learn.md brain.md)
OC_HOOK_GLOB="$CC/hooks"          # apply 装的 oc-*.sh + lib/;用户自己的 hook 不该叫 oc-*
declare -a TARGETS=()
for c in "${OC_COMMANDS[@]}"; do [ -f "$CC/commands/$c" ] && TARGETS+=("$CC/commands/$c"); done
[ -d "$CC/agents" ] && while IFS= read -r f; do TARGETS+=("$f"); done \
  < <(grep -l "OC generated\|oc-generated\|one-creator" "$CC"/agents/*.md 2>/dev/null || true)
[ -d "$OC_HOOK_GLOB" ] && while IFS= read -r f; do TARGETS+=("$f"); done \
  < <(find "$OC_HOOK_GLOB" -maxdepth 1 -name "oc-*.sh" 2>/dev/null; find "$OC_HOOK_GLOB/lib" -maxdepth 1 \( -name "oc*.py" -o -name "squad*.py" -o -name "*.py" \) 2>/dev/null || true)
[ -d "$CC/.oc-squad" ] && TARGETS+=("$CC/.oc-squad")
[ -d "$CC/oc" ] && TARGETS+=("$CC/oc")                      # harness-version 戳
[ -f "$HOME/.local/bin/oc" ] && TARGETS+=("$HOME/.local/bin/oc")
[ -n "$PROJ" ] && [ -d "$PROJ/.oc" ] && TARGETS+=("$PROJ/.oc")

echo "== wipe(手侧 OC 痕迹)$([ $DRY = 1 ] && echo '[dry-run]') =="
for t in "${TARGETS[@]}"; do echo "  rm -rf $t"; done
echo "  claude mcp remove brain-mcp(用户级注册)"
[ -f "$CODEX/config.toml" ] && grep -q brain-mcp "$CODEX/config.toml" 2>/dev/null \
  && echo "  codex config.toml:需手动/脚本移除 [mcp_servers.brain-mcp] 段(本脚本只提示不动 codex 登录配置)"
echo "  (settings.json 里 OC hooks 接线:apply.sh 是合并写入,wipe 后残段无害——hook 文件已删即失效)"

if [ $DRY = 1 ]; then echo "→ 真删加 --yes"; exit 0; fi
for t in "${TARGETS[@]}"; do rm -rf "$t"; done
command -v claude >/dev/null 2>&1 && claude mcp remove brain-mcp >/dev/null 2>&1 || true
echo "✅ 手侧已抹净(登录态/用户自有文件未动)。重新接入 = curl <脑>/oc | sh → 项目里 oc join"

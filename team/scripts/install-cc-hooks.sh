#!/usr/bin/env bash
# install-cc-hooks.sh — 把 OC 自建 CC 插件(config-as-code,team/plugins/)装进一个【交互座舱 CC】。
#
# 这是 install-team.sh 之于「打工手 profile」的对应物,但目标是【人的 user-scope CC】
# (创始人 /home/claude-user/.claude、伙伴 /home/<partner>/.claude)——它们不是 roster 角色,
# 走 `claude plugin install --scope user`。源 = 本仓库 team/plugins/(随 team 走),装的是官方
# `claude plugin` blessed path,和你现有插件同一套机制。
#
# 当前装:oc-reflux(ADR 0021 学习回流 Stop-hook:会话末提示把高价值结论 reflux_deposit 回流回脑)。
#
# 用法:
#   install-cc-hooks.sh                 # 装进当前用户默认 ~/.claude(你自己的座舱)
#   install-cc-hooks.sh /home/tseme/.claude   # 装进指定 CLAUDE_CONFIG_DIR(给伙伴,配 sudo -u)
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MKT="$(cd "$HERE/../plugins" && pwd)"        # team/plugins = 本地 marketplace 根(.claude-plugin/marketplace.json)

[ -n "${1:-}" ] && export CLAUDE_CONFIG_DIR="$1"
TARGET="${CLAUDE_CONFIG_DIR:-$HOME/.claude}"

command -v claude >/dev/null 2>&1 || { echo "❌ 找不到 claude CLI"; exit 1; }
echo "装 OC 学习回流 hook(oc-reflux)→ ${TARGET}"
echo "  源(config-as-code): ${MKT}"

# add 已存在会报错 → 失败就 update;两者皆容错。
claude plugin marketplace add "$MKT" >/dev/null 2>&1 || claude plugin marketplace update oc-local >/dev/null 2>&1 || true
if claude plugin install oc-reflux@oc-local >/dev/null 2>&1; then
  echo "✅ oc-reflux 已装(scope: user)。下次开 CC 即生效:会话末自动提示回流(ADR 0021),每会话仅一次。"
else
  # 已装过则 install 可能非零退出;核对一下
  if claude plugin list 2>/dev/null | grep -q "oc-reflux"; then
    echo "✅ oc-reflux 已在位(此前已装)。"
  else
    echo "⚠ 安装失败 —— 手动核:claude plugin marketplace add \"$MKT\" && claude plugin install oc-reflux@oc-local"
    exit 1
  fi
fi

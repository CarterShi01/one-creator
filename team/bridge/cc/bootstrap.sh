#!/usr/bin/env bash
# team/bridge/cc/bootstrap.sh — [兼容别名] 一条命令把 OC 的 CC work-mode 装到任意一台机。
#
# 实体已收敛进同目录的 `oc-init.sh`(tailnet 自检 + 条件 pull + project.sh cc --apply
# + brain-mcp 座舱自动注册 + 可选 Windows 远程手 + 登录提示)。本名保留给既有跨机 runbook
# (docs/cc-codex-collab-standard.md、cc/README.md)的引用;新文档直接用 oc-init.sh。
#
# 用法不变:  OC_TS_IP=100.80.85.62 bash team/bridge/cc/bootstrap.sh
exec bash "$(cd "$(dirname "$0")" && pwd)/oc-init.sh" "$@"

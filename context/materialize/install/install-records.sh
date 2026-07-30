#!/usr/bin/env bash
# 兼容转发壳(ADR 0080 C2 过渡期)。
# 旧名 install-records.sh → 新名 install-context.sh(同目录)。
# records 已被收编为 Context 的一个承载,标准件从 idp-standards/records/ 迁入 context/。
# 项目侧产物路径与文件名一字未改;删除本壳前先确认没有 skill/runbook 还在念旧名。
set -euo pipefail
echo "⚠ install-records.sh 已更名 install-context.sh(ADR 0080);本壳为过渡期转发,请改用新名。" >&2
exec "$(cd "$(dirname "$0")" && pwd)/install-context.sh" "$@"

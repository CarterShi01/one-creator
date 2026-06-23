#!/usr/bin/env bash
# feishu_push.sh —— 宿主侧飞书推送(ADR 0042)。host claude -p worker 做 evolve 时调它推报告。
# 宿主沙箱够不到 open.feishu.cn → 经 docker exec 进有 egress 的 oc-inbox-watcher 容器调 lark_notify。
# 凭证从根 .env 取(不打印)。用法:feishu_push.sh "<消息>"
set -uo pipefail
MSG="${1:?usage: feishu_push.sh <message>}"
ENVF="${OC_ROOT_ENV:-/home/claude-user/workspace/one-creator/.env}"
set -a; . "$ENVF" 2>/dev/null || true; set +a
exec docker exec \
  -e LARK_APP_ID="${LARK_APP_ID:-}" -e LARK_APP_SECRET="${LARK_APP_SECRET:-}" -e LARK_NOTIFY_CHAT_ID="${LARK_NOTIFY_CHAT_ID:-}" \
  oc-inbox-watcher python3 /one-creator/brain-mcp/lark_notify.py send "$MSG"

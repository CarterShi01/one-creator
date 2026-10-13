#!/usr/bin/env bash
# 飞书用户令牌自动刷新 —— 用 .env 里的 refresh_token 换新 access(+滚动新 refresh),
# 写回 .env,再 recreate lark-mcp 容器让它从原生环境变量读取新 token。
#
# 背景:lark-mcp 以 `USER_ACCESS_TOKEN` 跑用户身份;该 token ~2h 过期、不自刷新
# (应用授不了 lark-mcp 原生 login 需要的本地回调)。refresh_token 7 天滚动有效,
# 只要 7 天内刷过就一直续。本脚本由 cron 每小时跑一次(远小于 2h)。
#
# cron(运行用户需有 Docker 权限):
#   25 * * * * /home/claude-user/workspace/one-creator/substrate/tool_access/providers/lark/lark-refresh.sh >> /tmp/lark-refresh.log 2>&1
set -euo pipefail
REPO_ROOT=$(cd "$(dirname "$0")/../../../.." && pwd)
cd "$REPO_ROOT"
ENV=.env
RESPONSE_FILE=$(mktemp /tmp/oc-lark-refresh.XXXXXX)
chmod 600 "$RESPONSE_FILE"
trap 'shred -u "$RESPONSE_FILE"' EXIT

ID=$(grep -E '^LARK_APP_ID='      "$ENV" | cut -d= -f2-)
SEC=$(grep -E '^LARK_APP_SECRET=' "$ENV" | cut -d= -f2-)
RT=$(grep -E '^LARK_USER_REFRESH=' "$ENV" | cut -d= -f2-)
[ -z "$RT" ] && { echo "$(date -Is) [lark-refresh] no refresh_token in .env, abort"; exit 1; }

printf '{"grant_type":"refresh_token","client_id":"%s","client_secret":"%s","refresh_token":"%s"}' \
  "$ID" "$SEC" "$RT" | curl -sS -m20 -X POST 'https://open.feishu.cn/open-apis/authen/v2/oauth/token' \
  -H 'Content-Type: application/json' \
  --data-binary @- > "$RESPONSE_FILE"

# 解析 + 原子写回(不把 token 放进 argv 或日志)
python3 - "$ENV" "$RESPONSE_FILE" <<'PY'
import json, os, re, stat, sys
from pathlib import Path

env_path = Path(sys.argv[1])
d = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
at = d.get('access_token'); rt = d.get('refresh_token')
if not at:
    print('refresh FAILED: code=%s msg=%s' % (d.get('code'), d.get('msg') or d.get('error_description')))
    sys.exit(1)
s = env_path.read_text(encoding="utf-8")
s = re.sub(r'(?m)^LARK_USER_TOKEN=.*$', 'LARK_USER_TOKEN=' + at, s)
if rt:
    s = re.sub(r'(?m)^LARK_USER_REFRESH=.*$', 'LARK_USER_REFRESH=' + rt, s)
temporary = env_path.with_name(env_path.name + '.lark-refresh')
temporary.write_text(s, encoding="utf-8")
os.chmod(temporary, stat.S_IMODE(env_path.stat().st_mode))
os.replace(temporary, env_path)
print('access refreshed (len %d), rolled refresh: %s' % (len(at), bool(rt)))
PY

# recreate lark-mcp,让它用新 token(几秒 blip,AgentGatewayChannel 自动重连)
docker compose --project-name one-creator --project-directory "$REPO_ROOT" \
  --env-file "$ENV" -f "$REPO_ROOT/ops/compose/stack.yml" \
  up -d --no-deps --force-recreate lark-mcp >/dev/null
echo "$(date -Is) [lark-refresh] done"

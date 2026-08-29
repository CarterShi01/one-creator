#!/usr/bin/env bash
# 飞书用户令牌自动刷新 —— 用 .env 里的 refresh_token 换新 access(+滚动新 refresh),
# 写回 .env,再 recreate lark-mcp 容器让它读到新 -u token。
#
# 背景:lark-mcp 以 `-u <user_access_token>` 跑用户身份;该 token ~2h 过期、不自刷新
# (应用授不了 lark-mcp 原生 login 需要的本地回调)。refresh_token 7 天滚动有效,
# 只要 7 天内刷过就一直续。本脚本由 cron 每小时跑一次(远小于 2h)。
#
# cron(root,因为要 docker;用户在宿主机加):
#   0 * * * * /home/claude-user/workspace/one-creator/substrate/tool_access/providers/lark/lark-refresh.sh >> /var/log/lark-refresh.log 2>&1
set -euo pipefail
cd "$(dirname "$0")/../../.."
ENV=.env

ID=$(grep -E '^LARK_APP_ID='      "$ENV" | cut -d= -f2-)
SEC=$(grep -E '^LARK_APP_SECRET=' "$ENV" | cut -d= -f2-)
RT=$(grep -E '^LARK_USER_REFRESH=' "$ENV" | cut -d= -f2-)
[ -z "$RT" ] && { echo "$(date -Is) [lark-refresh] no refresh_token in .env, abort"; exit 1; }

RESP=$(curl -s -m20 -X POST 'https://open.feishu.cn/open-apis/authen/v2/oauth/token' \
  -H 'Content-Type: application/json' \
  -d "{\"grant_type\":\"refresh_token\",\"client_id\":\"$ID\",\"client_secret\":\"$SEC\",\"refresh_token\":\"$RT\"}")

# 解析 + 写回(不回显 token 值)
python3 - "$RESP" <<'PY'
import sys, json, re
d = json.loads(sys.argv[1])
at = d.get('access_token'); rt = d.get('refresh_token')
if not at:
    print('refresh FAILED: code=%s msg=%s' % (d.get('code'), d.get('msg') or d.get('error_description')))
    sys.exit(1)
s = open('.env').read()
s = re.sub(r'(?m)^LARK_USER_TOKEN=.*$', 'LARK_USER_TOKEN=' + at, s)
if rt:
    s = re.sub(r'(?m)^LARK_USER_REFRESH=.*$', 'LARK_USER_REFRESH=' + rt, s)
open('.env', 'w').write(s)
print('access refreshed (len %d), rolled refresh: %s' % (len(at), bool(rt)))
PY

# recreate lark-mcp,让它用新 token(几秒 blip,Hermes 自动重连)
docker compose up -d lark-mcp >/dev/null
echo "$(date -Is) [lark-refresh] done"

#!/usr/bin/env bash
# notebook-public-up.sh — 一键把 notebook 编辑器开到公网子域名 notebook.enjoyapier.cloud
# (网关闸 = IP 白名单)。把 docs/remote-access.md 的「notebook 子域名」步骤收拢成一条幂等命令。
#
# 你需先手动做两件(脚本做不了):
#   1. DNS:加 A 记录 notebook.enjoyapier.cloud → 本机公网 IP(改你的 DNS 服务商)
#   2. .env 填 SB_USER=用户:强口令(SilverBullet 登录),并 `docker compose up -d silverbullet` 让其生效
#
# 脚本做(全幂等、可重跑):
#   ① certbot 把现有 enjoyapier.cloud 证书扩到子域名(已覆盖则跳过)—— 先于装闸,避免白名单挡 ACME
#   ② 写 /etc/nginx/oc-notebook-allow.conf(你的 IP 白名单 + deny all)
#   ③ 装站点 conf → sites-available/oc-notebook 并 enable
#   ④ nginx -t && reload;curl 自测
#
# 用法(在 VPS、需 root):  sudo ./scripts/notebook-public-up.sh <你的固定IP> [更多IP/CIDR...]
#   例:  sudo ./scripts/notebook-public-up.sh 203.0.113.4
#   想换 mTLS 而非 IP 白名单:见 conf 注释 + docs/remote-access.md(不用本脚本)。
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
ROOT="$(pwd)"

DOMAIN=notebook.enjoyapier.cloud
BASE=enjoyapier.cloud
SITE=oc-notebook
SRC="$ROOT/deploy/nginx/notebook.enjoyapier.cloud.conf"
ALLOW_INC=/etc/nginx/oc-notebook-allow.conf

[ "$(id -u)" = 0 ] || { echo "✗ 需要 root:请用  sudo $0 <你的IP> [更多...]"; exit 2; }
[ $# -ge 1 ]       || { echo "用法: sudo $0 <你的固定IP> [更多IP/CIDR...]"; exit 2; }

# 0) 前置:SB_USER 必须已设(公网绝不裸暴露)
if ! grep -qE '^SB_USER=..*' "$ROOT/.env" 2>/dev/null; then
  echo "✗ $ROOT/.env 里 SB_USER 为空/缺失。先填 SB_USER=用户:强口令 并 docker compose up -d silverbullet,再重跑。"
  exit 1
fi

# 0b) DNS sanity(非致命,只提示):证书签发(HTTP-01)要求 DNS 已指向本机
myip="$(curl -fsS --max-time 5 https://api.ipify.org 2>/dev/null || true)"
dnsip="$(getent hosts "$DOMAIN" | awk '{print $1; exit}' || true)"
if [ -n "$myip" ] && [ -n "$dnsip" ] && [ "$myip" != "$dnsip" ]; then
  echo "⚠ DNS:$DOMAIN → ${dnsip:-(无)},本机公网 → $myip,不一致 → 证书会签发失败。请先把 A 记录指对再重跑。"
fi

# 1) 证书:扩到子域名(幂等:已覆盖则跳过)。先于装闸,免得 IP 白名单挡掉 Let's Encrypt 的校验。
echo "[nb-up] 1/4 证书覆盖 $DOMAIN ..."
if certbot certificates 2>/dev/null | grep -q "$DOMAIN"; then
  echo "         已覆盖,跳过。"
else
  certbot certonly --nginx --expand -d "$BASE" -d "$DOMAIN" -n || {
    echo "✗ certbot 失败。确认 DNS 已指向本机、80/443 通,然后手动:"
    echo "    sudo certbot certonly --nginx --expand -d $BASE -d $DOMAIN"
    exit 1
  }
fi

# 2) IP 白名单 include(你的 IP + deny all)
echo "[nb-up] 2/4 写 IP 白名单 $ALLOW_INC ..."
{ for ip in "$@"; do echo "allow $ip;"; done; echo "deny all;"; } > "$ALLOW_INC"
sed 's/^/         /' "$ALLOW_INC"

# 3) 装站点 + enable
echo "[nb-up] 3/4 安装并启用站点 $SITE ..."
cp "$SRC" "/etc/nginx/sites-available/$SITE"
ln -sf "/etc/nginx/sites-available/$SITE" "/etc/nginx/sites-enabled/$SITE"

# 4) 测试 + reload + 自测
echo "[nb-up] 4/4 nginx -t && reload + 自测 ..."
nginx -t
systemctl reload nginx
sleep 1
code="$(curl -s -o /dev/null -w '%{http_code}' -I "https://$DOMAIN" 2>/dev/null || echo '???')"
echo "         本机 GET https://$DOMAIN → HTTP $code"
echo "         (本机 IP 不在白名单时是 403 = 闸在生效,正常;真正验证请从白名单 IP 的设备打开)"
echo "[nb-up] ✅ 完成。从白名单 IP 用浏览器开 https://$DOMAIN,用 SB_USER 登录。"
echo "[nb-up]    停用:sudo rm -f /etc/nginx/sites-enabled/$SITE && sudo nginx -t && sudo systemctl reload nginx"

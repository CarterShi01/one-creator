#!/usr/bin/env bash
# notebook-public-up.sh — 一键把 notebook 编辑器开到公网子域名 notebook.enjoyapier.cloud。
# 把 docs/remote-access.md 的「notebook 子域名」步骤收拢成一条幂等命令。
#
# 你需先手动做两件(脚本做不了):
#   1. DNS:加 A 记录 notebook.enjoyapier.cloud → 本机公网 IP(改你的 DNS 服务商)
#   2. .env 填 SB_USER=用户:强口令(SilverBullet 登录,必填),并 `docker compose up -d silverbullet` 让其生效
#
# 网关策略(由是否传 IP 决定):
#   · 不传 IP   = 仅密码模式(SB_USER 守门,同 webui 的暴露姿势)。最简,任何网络/设备可访问。
#   · 传 IP     = 在密码之上再加 IP 白名单(只放行这些 IP)。
#   · 想要 mTLS = 不用本脚本,见 conf 注释 + docs/remote-access.md。
#
# 脚本做(全幂等、可重跑):
#   ① certbot 把现有 enjoyapier.cloud 证书扩到子域名(已覆盖则跳过)
#   ② 写 /etc/nginx/oc-notebook-allow.conf(传 IP→白名单+deny all;不传→无限制占位)
#   ③ 装站点 conf → sites-available/oc-notebook 并 enable
#   ④ nginx -t && reload;curl 自测
#
# 用法(在 VPS、需 root):
#   sudo ./oc_app/modules/notebook/operations/notebook-public-up.sh                 # 仅密码模式(推荐起步)
#   sudo ./oc_app/modules/notebook/operations/notebook-public-up.sh 1.2.3.4 ...     # 额外加 IP 白名单
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
ROOT="$(pwd)"

DOMAIN=notebook.enjoyapier.cloud
BASE=enjoyapier.cloud
SITE=oc-notebook
SRC="$ROOT/ops/host/nginx/notebook.enjoyapier.cloud.conf"
ALLOW_INC=/etc/nginx/oc-notebook-allow.conf

[ "$(id -u)" = 0 ] || { echo "✗ 需要 root:请用  sudo $0 [IP...]"; exit 2; }

# 0) 前置:SB_USER 必须已设(公网绝不无密码裸暴露——这条永远强制)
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

# 1) 证书:扩到子域名(幂等:已覆盖则跳过)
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

# 2) 网关 include:传 IP→白名单;不传→仅密码(无 IP 限制)
echo "[nb-up] 2/4 写网关 include $ALLOW_INC ..."
if [ $# -ge 1 ]; then
  { for ip in "$@"; do echo "allow $ip;"; done; echo "deny all;"; } > "$ALLOW_INC"
  echo "         IP 白名单(+ SB_USER):"
  sed 's/^/           /' "$ALLOW_INC"
else
  printf '# 仅密码模式:无 IP 限制,靠 SB_USER 守门(同 webui 的暴露姿势)。\n# 想加 IP 白名单:重跑本脚本并带上 IP 参数。\n' > "$ALLOW_INC"
  echo "         ⚠️ 仅密码模式(无 IP 限制)—— 确保 SB_USER 是强口令。"
fi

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
echo "         本机 GET https://$DOMAIN → HTTP $code  (200/302 = SilverBullet 登录页,鉴权已开,正常;若设了 IP 白名单且本机不在内则 403)"
echo "[nb-up] ✅ 完成。浏览器开 https://$DOMAIN,用 SB_USER 登录。"
echo "[nb-up]    停用:sudo rm -f /etc/nginx/sites-enabled/$SITE && sudo nginx -t && sudo systemctl reload nginx"

#!/bin/sh
# derper 启动:把 host 的 Let's Encrypt 证书复制成 derper -certmode manual 期望的命名,再起 derper。
# 复用现有 enjoyapier.cloud 证书(需 certbot --expand 含 derp.enjoyapier.cloud);LE 续期后【重启本容器】即更新。
set -e
HOST="${DERP_HOSTNAME:-derp.enjoyapier.cloud}"
LE="/etc/letsencrypt/live/enjoyapier.cloud"
mkdir -p /certs

if [ -f "$LE/fullchain.pem" ]; then
  cp -L "$LE/fullchain.pem" "/certs/${HOST}.crt"
  cp -L "$LE/privkey.pem"  "/certs/${HOST}.key"
else
  echo "⚠ 没找到 $LE/fullchain.pem —— 先 certbot --expand 把 derp.$HOST 加进证书,并把 /etc/letsencrypt 挂进来(:ro)。"
  exit 1
fi

# -a :8443      HTTPS DERP 监听(避开 nginx 占的 443;derp-map 里写 DERPPort=8443)
# -http-port -1 关掉明文 HTTP(nginx 占 80;DERP 走 HTTPS)
# -stun         开 STUN(UDP 3478)帮 NAT 打洞,直连优先、连不上才走中继
# -certmode manual + -certdir /certs   用上面复制的 LE 证书
# -verify-clients  只为本 tailnet 节点中继(防陌生人白嫖你的 DERP)——靠挂进来的 tailscaled.sock 校验
exec /usr/local/bin/derper \
  -hostname "$HOST" \
  -a :8443 \
  -http-port -1 \
  -stun -stun-port 3478 \
  -certmode manual -certdir /certs \
  -verify-clients

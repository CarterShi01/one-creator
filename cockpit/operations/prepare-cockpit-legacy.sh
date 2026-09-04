#!/usr/bin/env bash
# Publish the retained Legacy artifact behind its rollback-only hostname.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SOURCE="${OC_LEGACY_SOURCE_ROOT:-/var/www/oc-cockpit}"
ROOT="${OC_LEGACY_WEB_ROOT:-/var/www/oc-cockpit-legacy}"
REVISION="${OC_LEGACY_REVISION:-pre-next-$(date -u +%Y%m%dT%H%M%SZ)}"
SITE="/etc/nginx/sites-available/oc-cockpit-legacy"
HOST="oc-legacy.enjoyapier.cloud"

[ "$(id -u)" -eq 0 ] || { echo "run as root on the public host" >&2; exit 1; }
getent ahostsv4 "$HOST" >/dev/null || { echo "$HOST has no IPv4 DNS record; refusing certificate/deployment" >&2; exit 2; }
[ -f "$SOURCE/index.html" ] || { echo "missing Legacy artifact: $SOURCE/index.html" >&2; exit 1; }
case "$REVISION" in *[!A-Za-z0-9._-]*|'') echo "invalid revision" >&2; exit 2;; esac

mkdir -p "$ROOT/releases/$REVISION"
cp -a "$SOURCE"/. "$ROOT/releases/$REVISION"/
chown -R root:root "$ROOT/releases/$REVISION"
find "$ROOT/releases/$REVISION" -type d -exec chmod 755 {} +
find "$ROOT/releases/$REVISION" -type f -exec chmod 644 {} +
ln -sfn "releases/$REVISION" "$ROOT/current.next"
mv -Tf "$ROOT/current.next" "$ROOT/current"

install -D -m 0644 "$HERE/oc-cockpit-legacy-app.conf" /etc/nginx/snippets/oc-cockpit-legacy-app.conf
if [ -f "/etc/letsencrypt/live/$HOST/fullchain.pem" ]; then
  install -m 0644 "$HERE/cockpit-legacy.nginx.tls.conf.example" "$SITE"
else
  install -m 0644 "$HERE/cockpit-legacy.nginx.conf.example" "$SITE"
  ln -sfn "$SITE" /etc/nginx/sites-enabled/oc-cockpit-legacy
  nginx -t
  systemctl reload nginx
  certbot --nginx --non-interactive --redirect --agree-tos --register-unsafely-without-email -d "$HOST"
  install -m 0644 "$HERE/cockpit-legacy.nginx.tls.conf.example" "$SITE"
fi
ln -sfn "$SITE" /etc/nginx/sites-enabled/oc-cockpit-legacy
nginx -t
systemctl reload nginx

curl -fsS "https://$HOST/" | grep -Fq '<title>oc-cockpit</title>'
curl -fsS "https://$HOST/api/health" | grep -Fq '"ok":true'
curl -fsS "https://$HOST/?v=map&kind=projects" >/dev/null
printf 'Legacy rollback origin ready revision=%s host=%s\n' "$REVISION" "$HOST"

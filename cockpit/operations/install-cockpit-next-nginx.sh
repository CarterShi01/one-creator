#!/usr/bin/env bash
# First-install the isolated oc-next nginx site and obtain its own TLS certificate.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HTTP_SOURCE="$HERE/cockpit-next.nginx.conf.example"
TLS_SOURCE="$HERE/cockpit-next.nginx.tls.conf.example"
APP_SOURCE="$HERE/oc-cockpit-next-app.conf"
SETUP_SOURCE="$HERE/oc-device-setup.conf"
SITE="/etc/nginx/sites-available/oc-cockpit-next"
ENABLED="/etc/nginx/sites-enabled/oc-cockpit-next"
SERVER_NAME="oc-next.enjoyapier.cloud"
STATIC_ROOT="/var/www/oc-cockpit-next/current"
ALPINE_IMAGE="${OC_DEPLOY_ALPINE_IMAGE:-alpine:3.20}"

[ -f "$HTTP_SOURCE" ] || { echo "missing $HTTP_SOURCE" >&2; exit 1; }
[ -f "$TLS_SOURCE" ] || { echo "missing $TLS_SOURCE" >&2; exit 1; }
[ -f "$APP_SOURCE" ] || { echo "missing $APP_SOURCE" >&2; exit 1; }
[ -f "$SETUP_SOURCE" ] || { echo "missing $SETUP_SOURCE" >&2; exit 1; }
[ -f "$STATIC_ROOT/index.html" ] || { echo "publish Cockpit Next before installing nginx" >&2; exit 1; }
command -v docker >/dev/null 2>&1 || { echo "docker is required" >&2; exit 1; }

host_root() {
  # certbot in the chroot reads the host's 127.0.0.53 resolver; host networking
  # is required or that loopback address points at the temporary container.
  docker run --rm --privileged --pid=host --network host -v /:/host "$ALPINE_IMAGE" chroot /host "$@"
}

install_config() {
  local wrapper="$1"
  docker run --rm \
    -v "$wrapper:/wrapper:ro" \
    -v "$APP_SOURCE:/app-snippet:ro" \
    -v "$SETUP_SOURCE:/setup-snippet:ro" \
    -v /etc/nginx:/etc/nginx \
    "$ALPINE_IMAGE" sh -ec '
      install -D -m 0644 /wrapper /etc/nginx/sites-available/oc-cockpit-next
      install -D -m 0644 /app-snippet /etc/nginx/snippets/oc-cockpit-next-app.conf
      install -D -m 0644 /setup-snippet /etc/nginx/snippets/oc-device-setup.conf
      ln -sfn /etc/nginx/sites-available/oc-cockpit-next /etc/nginx/sites-enabled/oc-cockpit-next
    '
}

if [ -f "$SITE" ]; then
  grep -Fq "server_name $SERVER_NAME;" "$SITE" || {
    echo "$SITE exists but does not own $SERVER_NAME" >&2
    exit 1
  }
fi

if docker run --rm -v /etc/letsencrypt:/certs:ro "$ALPINE_IMAGE" \
  test -f "/certs/live/$SERVER_NAME/fullchain.pem"; then
  install_config "$TLS_SOURCE"
else
  install_config "$HTTP_SOURCE"
  host_root /usr/sbin/nginx -t
  host_root /usr/sbin/nginx -s reload
  host_root /usr/bin/certbot --nginx --non-interactive --redirect --agree-tos \
    --register-unsafely-without-email -d "$SERVER_NAME"
  install_config "$TLS_SOURCE"
fi

host_root /usr/sbin/nginx -t
host_root /usr/sbin/nginx -s reload
printf 'nginx + TLS ready for https://%s/ root=%s\n' "$SERVER_NAME" "$STATIC_ROOT"

#!/usr/bin/env bash
# Install the canonical Cockpit site after a web release.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SITE_SOURCE="$HERE/cockpit-canonical-next.nginx.conf"
APP_SOURCE="$HERE/oc-cockpit-next-app.conf"
SETUP_SOURCE="$HERE/oc-device-setup.conf"
SITE="/etc/nginx/sites-available/oc-cockpit"
ENABLED="/etc/nginx/sites-enabled/oc-cockpit"
SERVER_NAME="oc.enjoyapier.cloud"
STATIC_ROOT="/var/www/oc-cockpit-next/current"
PUBLIC_ENTRY="/etc/nginx/snippets/contextoctopus-unified.conf"
PUBLIC_ROOT="/var/www/contextoctopus/current/index.html"
ALPINE_IMAGE="${OC_DEPLOY_ALPINE_IMAGE:-alpine:3.20}"

[ -f "$SITE_SOURCE" ] || { echo "missing $SITE_SOURCE" >&2; exit 1; }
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
  docker run --rm \
    -v "$SITE_SOURCE:/wrapper:ro" \
    -v "$APP_SOURCE:/app-snippet:ro" \
    -v "$SETUP_SOURCE:/setup-snippet:ro" \
    -v /etc/nginx:/etc/nginx \
    -v /var/www:/var/www:ro \
    -e PUBLIC_ENTRY="$PUBLIC_ENTRY" -e PUBLIC_ROOT="$PUBLIC_ROOT" \
    "$ALPINE_IMAGE" sh -ec '
      install -D -m 0644 /wrapper /etc/nginx/sites-available/oc-cockpit
      install -D -m 0644 /app-snippet /etc/nginx/snippets/oc-cockpit-next-app.conf
      install -D -m 0644 /setup-snippet /etc/nginx/snippets/oc-device-setup.conf
      if test -f "$PUBLIC_ENTRY" && test -f "$PUBLIC_ROOT"; then
        anchor="include /etc/nginx/snippets/oc-cockpit-next-app.conf;"
        include="include $PUBLIC_ENTRY;"
        grep -Fq "$anchor" /etc/nginx/sites-available/oc-cockpit
        sed -i "\#$anchor#a\\    $include" /etc/nginx/sites-available/oc-cockpit
        test "$(grep -Fc "$include" /etc/nginx/sites-available/oc-cockpit)" -eq 1
      fi
      ln -sfn /etc/nginx/sites-available/oc-cockpit /etc/nginx/sites-enabled/oc-cockpit
    '
}

if [ -f "$SITE" ]; then
  grep -Fq "server_name $SERVER_NAME;" "$SITE" || {
    echo "$SITE exists but does not own $SERVER_NAME" >&2
    exit 1
  }
fi

docker run --rm -v /etc/letsencrypt:/certs:ro "$ALPINE_IMAGE" \
  test -f "/certs/live/$SERVER_NAME/fullchain.pem" || {
    echo "missing existing canonical TLS certificate for $SERVER_NAME" >&2
    exit 1
  }
install_config

host_root /usr/sbin/nginx -t
host_root /usr/sbin/nginx -s reload
printf 'canonical nginx ready for https://%s/ root=%s\n' "$SERVER_NAME" "$STATIC_ROOT"

#!/usr/bin/env bash
# Idempotently enable Cockpit compression on the public nginx host.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SOURCE="$HERE/performance.nginx.conf"
SITE="${OC_COCKPIT_NGINX_SITE:-/etc/nginx/sites-available/oc-cockpit}"
SERVER_NAME="${OC_PANEL_SERVER_NAME:-oc.enjoyapier.cloud}"
SNIPPET="/etc/nginx/snippets/oc-cockpit-performance.conf"
INCLUDE="include $SNIPPET;"
ALPINE_IMAGE="${OC_DEPLOY_ALPINE_IMAGE:-alpine:3.20}"

case "$SERVER_NAME" in
  *[!A-Za-z0-9.-]*|'') echo "invalid OC_PANEL_SERVER_NAME: $SERVER_NAME" >&2; exit 2 ;;
esac
[ -f "$SOURCE" ] || { echo "missing $SOURCE" >&2; exit 1; }
[ -f "$SITE" ] || { echo "missing nginx site $SITE" >&2; exit 1; }

can_sudo() {
  command -v sudo >/dev/null 2>&1 && sudo -n true >/dev/null 2>&1
}

if can_sudo; then
  sudo install -D -m 0644 "$SOURCE" "$SNIPPET"
  if ! sudo grep -Fq "$INCLUDE" "$SITE"; then
    sudo cp -a "$SITE" "$SITE.oc-cockpit-performance.bak"
    line="$(sudo grep -nFm1 "server_name $SERVER_NAME;" "$SITE" | cut -d: -f1)"
    [ -n "$line" ] || { echo "server_name $SERVER_NAME not found in $SITE" >&2; exit 1; }
    sudo sed -i "${line}a\\    $INCLUDE" "$SITE"
  fi
  sudo nginx -t
  sudo systemctl reload nginx
else
  command -v docker >/dev/null 2>&1 || { echo "sudo unavailable and docker missing" >&2; exit 1; }
  docker run --rm \
    -e SERVER_NAME="$SERVER_NAME" -e SITE="$SITE" -e INCLUDE="$INCLUDE" \
    -v "$SOURCE:/source:ro" -v /etc/nginx:/etc/nginx "$ALPINE_IMAGE" sh -ec '
      install -D -m 0644 /source /etc/nginx/snippets/oc-cockpit-performance.conf
      if ! grep -Fq "$INCLUDE" "$SITE"; then
        cp -a "$SITE" "$SITE.oc-cockpit-performance.bak"
        line="$(grep -nFm1 "server_name $SERVER_NAME;" "$SITE" | cut -d: -f1)"
        [ -n "$line" ] || { echo "server_name $SERVER_NAME not found in $SITE" >&2; exit 1; }
        sed -i "${line}a\\    $INCLUDE" "$SITE"
      fi
    '
  if ! docker run --rm --privileged --pid=host -v /:/host "$ALPINE_IMAGE" \
      chroot /host /usr/sbin/nginx -t; then
    docker run --rm -v /etc/nginx:/etc/nginx "$ALPINE_IMAGE" sh -ec \
      "cp '$SITE.oc-cockpit-performance.bak' '$SITE'"
    echo "nginx validation failed; site restored from backup" >&2
    exit 1
  fi
  docker run --rm --privileged --pid=host -v /:/host "$ALPINE_IMAGE" \
    chroot /host /usr/sbin/nginx -s reload
fi

echo "✓ nginx Cockpit compression enabled ($SERVER_NAME)"

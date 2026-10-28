#!/usr/bin/env bash
# Temporarily expose the website below the existing Cockpit origin without
# changing Cockpit's root, API, authentication, or static asset routes.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEPLOY_HOST="${CONTEXTOCTOPUS_DEPLOY_HOST:-beijing-idea-factory}"
ALPINE_IMAGE="${CONTEXTOCTOPUS_ALPINE_IMAGE:-alpine:3.20}"
REMOTE_SOURCE="/home/deploy/contextoctopus-fallback.nginx.conf"

scp "$HERE/contextoctopus.fallback.nginx.conf" "$DEPLOY_HOST:$REMOTE_SOURCE"

ssh "$DEPLOY_HOST" "ALPINE_IMAGE='$ALPINE_IMAGE' REMOTE_SOURCE='$REMOTE_SOURCE' bash -s" <<'REMOTE_SCRIPT'
set -euo pipefail

SITE=/etc/nginx/sites-available/oc-cockpit
SNIPPET=/etc/nginx/snippets/contextoctopus-fallback.conf
INCLUDE="include $SNIPPET;"
BACKUP=/etc/nginx/sites-available/oc-cockpit.pre-contextoctopus-fallback

test -f /var/www/contextoctopus/current/index.html

docker run --rm \
  -e SITE="$SITE" -e SNIPPET="$SNIPPET" -e INCLUDE="$INCLUDE" -e BACKUP="$BACKUP" \
  -v "$REMOTE_SOURCE:/source:ro" -v /etc/nginx:/etc/nginx \
  "$ALPINE_IMAGE" sh -ec '
    grep -Fq "server_name oc.enjoyapier.cloud;" "$SITE"
    install -D -m 0644 /source "$SNIPPET"
    if ! grep -Fq "$INCLUDE" "$SITE"; then
      test ! -e "$BACKUP"
      cp -a "$SITE" "$BACKUP"
      anchor="include /etc/nginx/snippets/oc-cockpit-next-app.conf;"
      grep -Fq "$anchor" "$SITE"
      sed -i "\\#$anchor#a\\    $INCLUDE" "$SITE"
    fi
  '

host_root() {
  docker run --rm --privileged --pid=host --network host -v /:/host "$ALPINE_IMAGE" chroot /host "$@"
}

if ! host_root /usr/sbin/nginx -t; then
  docker run --rm -e SITE="$SITE" -e BACKUP="$BACKUP" -v /etc/nginx:/etc/nginx "$ALPINE_IMAGE" \
    sh -ec 'test -f "$BACKUP" && cp -a "$BACKUP" "$SITE"'
  echo "Nginx validation failed; restored the pre-fallback site" >&2
  exit 1
fi

host_root /usr/sbin/nginx -s reload
REMOTE_SCRIPT

curl --fail --silent --show-error --location --max-time 20 \
  https://oc.enjoyapier.cloud/contextoctopus/ >/dev/null
printf 'fallback smoke passed: https://oc.enjoyapier.cloud/contextoctopus/\n'

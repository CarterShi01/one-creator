#!/usr/bin/env bash
# Make the Website the public root while retaining Account, private Workspace,
# existing deep-link and API routes. Installation is exact-backup and fail-safe.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEPLOY_HOST="${CONTEXTOCTOPUS_DEPLOY_HOST:-beijing-idea-factory}"
ALPINE_IMAGE="${CONTEXTOCTOPUS_ALPINE_IMAGE:-alpine:3.20}"
REMOTE_SOURCE="/home/deploy/contextoctopus-unified.nginx.conf"
DESKTOP_MAP_SOURCE="$HERE/oc-cockpit-desktop-map.conf"
REMOTE_DESKTOP_MAP="/home/deploy/oc-cockpit-desktop-map.conf"

scp \
  "$HERE/contextoctopus.unified.nginx.conf" \
  "$DESKTOP_MAP_SOURCE" \
  "$DEPLOY_HOST:/home/deploy/"

ssh "$DEPLOY_HOST" \
  "ALPINE_IMAGE='$ALPINE_IMAGE' REMOTE_SOURCE='$REMOTE_SOURCE' REMOTE_DESKTOP_MAP='$REMOTE_DESKTOP_MAP' bash -s" \
  <<'REMOTE_SCRIPT'
set -euo pipefail

SITE=/etc/nginx/sites-available/oc-cockpit
SNIPPET=/etc/nginx/snippets/contextoctopus-unified.conf
DESKTOP_MAP=/etc/nginx/snippets/oc-cockpit-desktop-map.conf
DESKTOP_MAP_INCLUDE='include /etc/nginx/snippets/oc-cockpit-desktop-map.conf;'
OLD_INCLUDE='include /etc/nginx/snippets/contextoctopus-fallback.conf;'
NEW_INCLUDE="include $SNIPPET;"
BACKUP=/etc/nginx/sites-available/oc-cockpit.pre-contextoctopus-unified
SNIPPET_BACKUP=/etc/nginx/snippets/contextoctopus-unified.last-good.conf
ROLLBACK="$(mktemp -d /home/deploy/contextoctopus-unified-rollback.XXXXXX)"

cleanup() {
  find "$ROLLBACK" -mindepth 1 -delete
  rmdir "$ROLLBACK"
}
trap cleanup EXIT

test -f /var/www/contextoctopus/current/index.html
test -f /var/www/contextoctopus/current/privacy.html
test -f /var/www/oc-cockpit-next/current/index.html
test -f "$REMOTE_SOURCE"
test -f "$REMOTE_DESKTOP_MAP"

docker run --rm \
  -e SITE="$SITE" -e SNIPPET="$SNIPPET" -e DESKTOP_MAP="$DESKTOP_MAP" \
  -v /etc/nginx:/etc/nginx:ro -v "$ROLLBACK:/rollback" \
  "$ALPINE_IMAGE" sh -ec '
    cp -a "$SITE" /rollback/site
    if test -f "$SNIPPET"; then cp -a "$SNIPPET" /rollback/snippet; fi
    if test -f "$DESKTOP_MAP"; then cp -a "$DESKTOP_MAP" /rollback/desktop-map; fi
  '

docker run --rm \
  -e SITE="$SITE" -e SNIPPET="$SNIPPET" -e OLD_INCLUDE="$OLD_INCLUDE" \
  -e NEW_INCLUDE="$NEW_INCLUDE" -e BACKUP="$BACKUP" -e SNIPPET_BACKUP="$SNIPPET_BACKUP" \
  -e DESKTOP_MAP="$DESKTOP_MAP" -e DESKTOP_MAP_INCLUDE="$DESKTOP_MAP_INCLUDE" \
  -v "$REMOTE_SOURCE:/source:ro" -v "$REMOTE_DESKTOP_MAP:/desktop-map:ro" \
  -v /etc/nginx:/etc/nginx \
  "$ALPINE_IMAGE" sh -ec '
    grep -Fq "server_name oc.enjoyapier.cloud;" "$SITE"
    if test ! -e "$BACKUP"; then cp -a "$SITE" "$BACKUP"; fi
    if test -f "$SNIPPET"; then cp -a "$SNIPPET" "$SNIPPET_BACKUP"; fi
    install -D -m 0644 /source "$SNIPPET"
    install -D -m 0644 /desktop-map "$DESKTOP_MAP"
    if ! grep -Fqx "$DESKTOP_MAP_INCLUDE" "$SITE"; then
      sed -i "1i$DESKTOP_MAP_INCLUDE\n" "$SITE"
    fi
    if grep -Fq "$OLD_INCLUDE" "$SITE"; then
      sed -i "s#$OLD_INCLUDE#$NEW_INCLUDE#" "$SITE"
    elif ! grep -Fq "$NEW_INCLUDE" "$SITE"; then
      anchor="include /etc/nginx/snippets/oc-cockpit-next-app.conf;"
      grep -Fq "$anchor" "$SITE"
      sed -i "\#$anchor#a\    $NEW_INCLUDE" "$SITE"
    fi
    test "$(grep -Fc "$NEW_INCLUDE" "$SITE")" -eq 1
  '

host_root() {
  docker run --rm --privileged --pid=host --network host -v /:/host "$ALPINE_IMAGE" chroot /host "$@"
}

if ! host_root /usr/sbin/nginx -t; then
  docker run --rm \
    -e SITE="$SITE" -e SNIPPET="$SNIPPET" -e DESKTOP_MAP="$DESKTOP_MAP" \
    -v "$ROLLBACK:/rollback:ro" -v /etc/nginx:/etc/nginx \
    "$ALPINE_IMAGE" sh -ec '
      cp -a /rollback/site "$SITE"
      if test -f /rollback/snippet; then cp -a /rollback/snippet "$SNIPPET"; else rm -f "$SNIPPET"; fi
      if test -f /rollback/desktop-map; then cp -a /rollback/desktop-map "$DESKTOP_MAP"; else rm -f "$DESKTOP_MAP"; fi
    '
  host_root /usr/sbin/nginx -t
  echo "Nginx validation failed; restored the exact pre-attempt site and snippets" >&2
  exit 1
fi

host_root /usr/sbin/nginx -s reload
REMOTE_SCRIPT

ROLLBACK_REQUIRED=1
rollback_on_smoke_failure() {
  trap - ERR
  if [ "$ROLLBACK_REQUIRED" -eq 1 ]; then
    echo "Public smoke failed; restoring the exact pre-unification site" >&2
    CONTEXTOCTOPUS_DEPLOY_HOST="$DEPLOY_HOST" \
      CONTEXTOCTOPUS_ALPINE_IMAGE="$ALPINE_IMAGE" \
      "$HERE/rollback-unified-entry.sh"
  fi
}
trap rollback_on_smoke_failure ERR

homepage="$(curl --fail --silent --show-error --max-time 20 https://oc.enjoyapier.cloud/)"
app="$(curl --fail --silent --show-error --max-time 20 https://oc.enjoyapier.cloud/account)"
retired_native_auth="$(curl --silent --show-error --max-time 20 --output /dev/null --write-out '%{http_code} %{redirect_url}' https://oc.enjoyapier.cloud/desktop-auth)"
deep_link="$(curl --fail --silent --show-error --max-time 20 'https://oc.enjoyapier.cloud/?v=map&kind=projects')"

grep -Fq 'Keep the work.' <<<"$homepage"
grep -Fq '<title>Account · ContextOctopus</title>' <<<"$app"
[[ "$retired_native_auth" == "308 https://oc.enjoyapier.cloud/account" ]]
grep -Fq 'name="oc-build-revision"' <<<"$deep_link"
curl --fail --silent --show-error --max-time 20 https://oc.enjoyapier.cloud/privacy.html >/dev/null
ROLLBACK_REQUIRED=0
trap - ERR
printf 'unified entry smoke passed: public downloads + /account + retired /desktop-auth\n'

#!/usr/bin/env bash
# Make the Website the public root while retaining Account, private Workspace,
# existing deep-link and API routes. Installation is exact-backup and fail-safe.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEPLOY_HOST="${CONTEXTOCTOPUS_DEPLOY_HOST:-beijing-idea-factory}"
ALPINE_IMAGE="${CONTEXTOCTOPUS_ALPINE_IMAGE:-alpine:3.20}"
REMOTE_SOURCE="/home/deploy/contextoctopus-unified.nginx.conf"

scp "$HERE/contextoctopus.unified.nginx.conf" "$DEPLOY_HOST:$REMOTE_SOURCE"

ssh "$DEPLOY_HOST" "ALPINE_IMAGE='$ALPINE_IMAGE' REMOTE_SOURCE='$REMOTE_SOURCE' bash -s" <<'REMOTE_SCRIPT'
set -euo pipefail

SITE=/etc/nginx/sites-available/oc-cockpit
SNIPPET=/etc/nginx/snippets/contextoctopus-unified.conf
OLD_INCLUDE='include /etc/nginx/snippets/contextoctopus-fallback.conf;'
NEW_INCLUDE="include $SNIPPET;"
BACKUP=/etc/nginx/sites-available/oc-cockpit.pre-contextoctopus-unified
SNIPPET_BACKUP=/etc/nginx/snippets/contextoctopus-unified.last-good.conf

test -f /var/www/contextoctopus/current/index.html
test -f /var/www/contextoctopus/current/privacy.html
test -f /var/www/oc-cockpit-next/current/index.html

docker run --rm \
  -e SITE="$SITE" -e SNIPPET="$SNIPPET" -e OLD_INCLUDE="$OLD_INCLUDE" \
  -e NEW_INCLUDE="$NEW_INCLUDE" -e BACKUP="$BACKUP" -e SNIPPET_BACKUP="$SNIPPET_BACKUP" \
  -v "$REMOTE_SOURCE:/source:ro" -v /etc/nginx:/etc/nginx \
  "$ALPINE_IMAGE" sh -ec '
    grep -Fq "server_name oc.enjoyapier.cloud;" "$SITE"
    if test ! -e "$BACKUP"; then cp -a "$SITE" "$BACKUP"; fi
    if test -f "$SNIPPET"; then cp -a "$SNIPPET" "$SNIPPET_BACKUP"; fi
    install -D -m 0644 /source "$SNIPPET"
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
  docker run --rm -e SITE="$SITE" -e BACKUP="$BACKUP" -v /etc/nginx:/etc/nginx "$ALPINE_IMAGE" \
    sh -ec 'cp -a "$BACKUP" "$SITE"'
  echo "Nginx validation failed; restored the exact pre-unification site" >&2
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
native_auth="$(curl --fail --silent --show-error --max-time 20 https://oc.enjoyapier.cloud/desktop-auth)"
deep_link="$(curl --fail --silent --show-error --max-time 20 'https://oc.enjoyapier.cloud/?v=map&kind=projects')"

grep -Fq 'Keep the work.' <<<"$homepage"
grep -Fq 'name="oc-build-revision"' <<<"$app"
grep -Fq 'name="oc-build-revision"' <<<"$native_auth"
grep -Fq 'name="oc-build-revision"' <<<"$deep_link"
curl --fail --silent --show-error --max-time 20 https://oc.enjoyapier.cloud/privacy.html >/dev/null
ROLLBACK_REQUIRED=0
trap - ERR
printf 'unified entry smoke passed: public downloads + /account + /desktop-auth\n'

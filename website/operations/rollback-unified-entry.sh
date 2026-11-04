#!/usr/bin/env bash
# Restore the immediate last-known-good unified route snippet. The original
# pre-unification site remains a fallback for the first installation only.
set -euo pipefail

DEPLOY_HOST="${CONTEXTOCTOPUS_DEPLOY_HOST:-beijing-idea-factory}"
ALPINE_IMAGE="${CONTEXTOCTOPUS_ALPINE_IMAGE:-alpine:3.20}"

ssh "$DEPLOY_HOST" "ALPINE_IMAGE='$ALPINE_IMAGE' bash -s" <<'REMOTE_SCRIPT'
set -euo pipefail

SITE=/etc/nginx/sites-available/oc-cockpit
SNIPPET=/etc/nginx/snippets/contextoctopus-unified.conf
SNIPPET_BACKUP=/etc/nginx/snippets/contextoctopus-unified.last-good.conf
SITE_BACKUP=/etc/nginx/sites-available/oc-cockpit.pre-contextoctopus-unified
mode=""

if test -f "$SNIPPET_BACKUP"; then
  docker run --rm -e SNIPPET="$SNIPPET" -e BACKUP="$SNIPPET_BACKUP" -v /etc/nginx:/etc/nginx "$ALPINE_IMAGE" \
    sh -ec 'cp -a "$BACKUP" "$SNIPPET"'
  mode=unified
else
  test -f "$SITE_BACKUP"
  docker run --rm -e SITE="$SITE" -e BACKUP="$SITE_BACKUP" -v /etc/nginx:/etc/nginx "$ALPINE_IMAGE" \
    sh -ec 'cp -a "$BACKUP" "$SITE"'
  mode=legacy
fi

host_root() {
  docker run --rm --privileged --pid=host --network host -v /:/host "$ALPINE_IMAGE" chroot /host "$@"
}

host_root /usr/sbin/nginx -t
host_root /usr/sbin/nginx -s reload
printf '%s\n' "$mode"
REMOTE_SCRIPT

homepage="$(curl --fail --silent --show-error --max-time 20 https://oc.enjoyapier.cloud/)"
if [[ "$homepage" == *'Keep the work.'* ]]; then
  printf 'unified entry rolled back to the last-known-good route snippet\n'
else
  grep -Fq 'name="oc-build-revision"' <<<"$homepage"
  printf 'first unified entry rolled back to the pre-unification Cockpit site\n'
fi

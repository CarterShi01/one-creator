#!/usr/bin/env bash
# Restore the exact Nginx site captured immediately before unified entry.
set -euo pipefail

DEPLOY_HOST="${CONTEXTOCTOPUS_DEPLOY_HOST:-beijing-idea-factory}"
ALPINE_IMAGE="${CONTEXTOCTOPUS_ALPINE_IMAGE:-alpine:3.20}"

ssh "$DEPLOY_HOST" "ALPINE_IMAGE='$ALPINE_IMAGE' bash -s" <<'REMOTE_SCRIPT'
set -euo pipefail

SITE=/etc/nginx/sites-available/oc-cockpit
BACKUP=/etc/nginx/sites-available/oc-cockpit.pre-contextoctopus-unified
test -f "$BACKUP"

docker run --rm -e SITE="$SITE" -e BACKUP="$BACKUP" -v /etc/nginx:/etc/nginx "$ALPINE_IMAGE" \
  sh -ec 'cp -a "$BACKUP" "$SITE"'

host_root() {
  docker run --rm --privileged --pid=host --network host -v /:/host "$ALPINE_IMAGE" chroot /host "$@"
}

host_root /usr/sbin/nginx -t
host_root /usr/sbin/nginx -s reload
REMOTE_SCRIPT

curl --fail --silent --show-error --max-time 20 https://oc.enjoyapier.cloud/ | grep -Fq 'name="oc-build-revision"'
printf 'unified entry rolled back; Cockpit owns https://oc.enjoyapier.cloud/ again\n'

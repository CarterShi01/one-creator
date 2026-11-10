#!/usr/bin/env bash
# Install the restricted receiver and /releases/ route on the existing public edge.
set -Eeuo pipefail
umask 077

die() {
  printf 'ContextOctopus fallback release edge: %s\n' "$*" >&2
  exit 1
}

[[ "${CONTEXTOCTOPUS_INSTALL_RELEASE_HOST:-}" == YES ]] || \
  die 'set CONTEXTOCTOPUS_INSTALL_RELEASE_HOST=YES for this production mutation'
[[ $# == 1 ]] || die 'usage: install-fallback-edge.sh /absolute/path/to/publisher-key.pub'

key_file="$1"
[[ "$key_file" == /* && "$key_file" != / && -f "$key_file" && ! -L "$key_file" ]] || \
  die 'publisher public key must be one absolute real file'
cookie_jar="${CONTEXTOCTOPUS_PREVIEW_COOKIE_JAR:-}"
[[ "$cookie_jar" == /* && -f "$cookie_jar" && ! -L "$cookie_jar" ]] || \
  die 'CONTEXTOCTOPUS_PREVIEW_COOKIE_JAR must be one absolute regular file'
[[ "$(stat -c '%a' "$cookie_jar")" == 600 ]] || \
  die 'CONTEXTOCTOPUS_PREVIEW_COOKIE_JAR must have mode 0600'

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo_root="$(cd "$here/../.." && pwd)"
deploy_host="${CONTEXTOCTOPUS_DEPLOY_HOST:-beijing-idea-factory}"
alpine_image="${CONTEXTOCTOPUS_ALPINE_IMAGE:-alpine:3.20}"
remote_stage=""

for command in ssh scp curl; do
  command -v "$command" >/dev/null 2>&1 || die "missing required command: $command"
done

remote_stage="$(ssh "$deploy_host" 'mktemp -d /home/deploy/contextoctopus-release-host.XXXXXX')"
case "$remote_stage" in
  /home/deploy/contextoctopus-release-host.*) ;;
  *) die "unexpected remote staging path: $remote_stage" ;;
esac
cleanup() {
  if [[ -n "$remote_stage" ]]; then
    ssh "$deploy_host" "find '$remote_stage' -mindepth 1 -delete && rmdir '$remote_stage'" \
      >/dev/null 2>&1 || true
  fi
}
trap cleanup EXIT

scp \
  "$repo_root/deployment/release_host.py" \
  "$here/install-host.sh" \
  "$here/oc.enjoyapier.cloud.nginx.conf" \
  "$deploy_host:$remote_stage/"
scp "$key_file" "$deploy_host:$remote_stage/publisher-key.pub"
scp "$cookie_jar" "$deploy_host:$remote_stage/preview.cookies"

ssh "$deploy_host" \
  "REMOTE_STAGE='$remote_stage' ALPINE_IMAGE='$alpine_image' CONTEXTOCTOPUS_INSTALL_RELEASE_HOST=YES bash -s" \
  <<'REMOTE_SCRIPT'
set -Eeuo pipefail

site=/etc/nginx/sites-available/oc-cockpit
snippet=/etc/nginx/snippets/contextoctopus-releases.conf
include='include /etc/nginx/snippets/contextoctopus-releases.conf;'
anchor='include /etc/nginx/snippets/contextoctopus-unified.conf;'
backup_root=/home/deploy/contextoctopus-release-host-backups
backup="$backup_root/$(date -u +%Y%m%dT%H%M%SZ)-oc-cockpit"
key_file="$REMOTE_STAGE/publisher-key.pub"
test -f "$key_file"
test -f "$REMOTE_STAGE/preview.cookies"
chmod 0600 "$REMOTE_STAGE/preview.cookies"
curl_auth=(--cookie "$REMOTE_STAGE/preview.cookies")

host_root() {
  docker run --rm --privileged --pid=host --network host -v /:/host \
    "$ALPINE_IMAGE" chroot /host "$@"
}

host_root /usr/bin/env CONTEXTOCTOPUS_INSTALL_RELEASE_HOST=YES \
  /bin/bash "$REMOTE_STAGE/install-host.sh" "$key_file"
mkdir -p "$backup_root"
cp -a "$site" "$backup"

rollback() {
  trap - ERR
  docker run --rm \
    -v /etc/nginx:/etc/nginx \
    -v "$backup:/backup:ro" \
    "$ALPINE_IMAGE" sh -ec 'cp -a /backup /etc/nginx/sites-available/oc-cockpit'
  host_root /usr/sbin/nginx -t
  host_root /usr/sbin/nginx -s reload
}
trap rollback ERR

docker run --rm \
  -v "$REMOTE_STAGE/oc.enjoyapier.cloud.nginx.conf:/source:ro" \
  -v /etc/nginx:/etc/nginx \
  -e SITE="$site" -e SNIPPET="$snippet" -e INCLUDE="$include" -e ANCHOR="$anchor" \
  "$ALPINE_IMAGE" sh -ec '
    grep -Fq "server_name oc.enjoyapier.cloud;" "$SITE"
    grep -Fq "$ANCHOR" "$SITE"
    install -D -m 0644 /source "$SNIPPET"
    if ! grep -Fq "$INCLUDE" "$SITE"; then
      sed -i "\\#$ANCHOR#a\\    $INCLUDE" "$SITE"
    fi
    test "$(grep -Fc "$INCLUDE" "$SITE")" -eq 1
  '

host_root /usr/sbin/nginx -t
host_root /usr/sbin/nginx -s reload
status="$(curl "${curl_auth[@]}" --silent --show-error --output /dev/null --write-out '%{http_code}' \
  --max-time 20 https://oc.enjoyapier.cloud/releases/.incoming/)"
test "$status" = 404
status="$(curl "${curl_auth[@]}" --silent --show-error --output /dev/null --write-out '%{http_code}' \
  --max-time 20 https://oc.enjoyapier.cloud/releases/native/not-published)"
test "$status" = 404
status="$(curl "${curl_auth[@]}" --silent --show-error --output /dev/null --write-out '%{http_code}' \
  --max-time 20 https://oc.enjoyapier.cloud/releases/)"
test "$status" = 404
anonymous="$(curl --fail --silent --show-error --max-time 20 \
  https://oc.enjoyapier.cloud/releases/native/not-published)"
grep -Fq 'OC / private preview' <<<"$anonymous"
homepage="$(curl "${curl_auth[@]}" --fail --silent --show-error --max-time 20 https://oc.enjoyapier.cloud/)"
grep -Fq 'Keep the work.' <<<"$homepage"
trap - ERR
printf 'Closed release edge installed; rollback=%s\n' "$backup"
REMOTE_SCRIPT

curl_auth=(--cookie "$cookie_jar")
status="$(curl "${curl_auth[@]}" --silent --show-error --output /dev/null --write-out '%{http_code}' \
  --max-time 20 https://oc.enjoyapier.cloud/releases/.incoming/)"
[[ "$status" == 404 ]] || die "private incoming route returned HTTP $status"
status="$(curl "${curl_auth[@]}" --silent --show-error --output /dev/null --write-out '%{http_code}' \
  --max-time 20 https://oc.enjoyapier.cloud/releases/native/not-published)"
[[ "$status" == 404 ]] || die "unpublished artifact route returned HTTP $status"
status="$(curl "${curl_auth[@]}" --silent --show-error --output /dev/null --write-out '%{http_code}' \
  --max-time 20 https://oc.enjoyapier.cloud/releases/)"
[[ "$status" == 404 ]] || die "closed release root returned HTTP $status"
anonymous="$(curl --fail --silent --show-error --max-time 20 \
  https://oc.enjoyapier.cloud/releases/native/not-published)"
grep -Fq 'OC / private preview' <<<"$anonymous" || die 'anonymous runtime route escaped the preview gate'
homepage="$(curl "${curl_auth[@]}" --fail --silent --show-error --max-time 20 https://oc.enjoyapier.cloud/)"
grep -Fq 'Keep the work.' <<<"$homepage" || die 'public website smoke failed'

printf 'Release host prepared with public acquisition closed\n'

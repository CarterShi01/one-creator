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

# Use the exact remote paths consumed below. The source file's local basename
# contains a dot (`contextoctopus.unified...`), while the intentionally stable
# remote handoff path contains a hyphen (`contextoctopus-unified...`). Copying
# both files to only the directory would leave the old handoff file untouched.
scp "$HERE/contextoctopus.unified.nginx.conf" "$DEPLOY_HOST:$REMOTE_SOURCE"
scp "$DESKTOP_MAP_SOURCE" "$DEPLOY_HOST:$REMOTE_DESKTOP_MAP"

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

SMOKE_DIR="$(mktemp -d)"
cleanup_smoke() {
  find "$SMOKE_DIR" -mindepth 1 -delete
  rmdir "$SMOKE_DIR"
}
trap cleanup_smoke EXIT

PREVIEW_ACCESS_CODE="${CONTEXTOCTOPUS_PREVIEW_ACCESS_CODE:-}"
PREVIEW_COOKIE_JAR="${CONTEXTOCTOPUS_PREVIEW_COOKIE_JAR:-}"
CURL_AUTH=()
if [[ -n "$PREVIEW_ACCESS_CODE" && -n "$PREVIEW_COOKIE_JAR" ]]; then
  echo 'set only one of CONTEXTOCTOPUS_PREVIEW_ACCESS_CODE or CONTEXTOCTOPUS_PREVIEW_COOKIE_JAR' >&2
  false
elif [[ -n "$PREVIEW_COOKIE_JAR" ]]; then
  [[ "$PREVIEW_COOKIE_JAR" == /* && -f "$PREVIEW_COOKIE_JAR" && ! -L "$PREVIEW_COOKIE_JAR" ]] || {
    echo 'CONTEXTOCTOPUS_PREVIEW_COOKIE_JAR must be one absolute regular file' >&2
    false
  }
  [[ "$(stat -c '%a' "$PREVIEW_COOKIE_JAR")" == 600 ]] || {
    echo 'CONTEXTOCTOPUS_PREVIEW_COOKIE_JAR must have mode 0600' >&2
    false
  }
  CURL_AUTH=(--cookie "$PREVIEW_COOKIE_JAR")
elif [[ -n "$PREVIEW_ACCESS_CODE" ]]; then
  [[ "$PREVIEW_ACCESS_CODE" =~ ^[A-Za-z0-9-]{20,128}$ ]] || {
    echo 'CONTEXTOCTOPUS_PREVIEW_ACCESS_CODE has an invalid format' >&2
    false
  }
  cookie_jar="$SMOKE_DIR/preview.cookies"
  access_status="$(curl --silent --show-error --max-time 20 \
    --output /dev/null --write-out '%{http_code}' \
    --cookie-jar "$cookie_jar" \
    --header 'Content-Type: application/json' \
    --data "{\"code\":\"$PREVIEW_ACCESS_CODE\"}" \
    https://oc.enjoyapier.cloud/api/preview/access)"
  [[ "$access_status" == 204 ]] || {
    printf 'Preview access smoke setup failed: HTTP %s\n' "$access_status" >&2
    false
  }
  CURL_AUTH=(--cookie "$cookie_jar")
else
  echo 'unified production smoke requires a preview code or an existing mode-0600 preview cookie jar' >&2
  false
fi

homepage=''
anonymous_homepage=''
app=''
retired_native_auth=''
deep_link=''
privacy_status=''
installer_status=''
server_catalog_status=''
releases_status=''
registry_status=''
native_bytes_status=''
autopilot_installer=''
autopilot_manifest=''
autopilot_archive_status=''
desktop_release_status=''
desktop_signature_status=''

smoke_once() {
  homepage="$(curl "${CURL_AUTH[@]}" --fail --silent --show-error --max-time 20 https://oc.enjoyapier.cloud/)" || return 1
  anonymous_homepage="$(curl --fail --silent --show-error --max-time 20 https://oc.enjoyapier.cloud/)" || return 1
  app="$(curl "${CURL_AUTH[@]}" --fail --silent --show-error --max-time 20 https://oc.enjoyapier.cloud/account)" || return 1
  retired_native_auth="$(curl "${CURL_AUTH[@]}" --silent --show-error --max-time 20 --output /dev/null --write-out '%{http_code} %{redirect_url}' https://oc.enjoyapier.cloud/desktop-auth)" || return 1
  deep_link="$(curl "${CURL_AUTH[@]}" --fail --silent --show-error --max-time 20 'https://oc.enjoyapier.cloud/?v=projects')" || return 1
  privacy_status="$(curl "${CURL_AUTH[@]}" --silent --show-error --max-time 20 --output /dev/null --write-out '%{http_code}' https://oc.enjoyapier.cloud/privacy.html)" || return 1
  installer_status="$(curl --silent --show-error --max-time 20 --output /dev/null --write-out '%{http_code}' https://oc.enjoyapier.cloud/install.sh)" || return 1
  server_catalog_status="$(curl --silent --show-error --max-time 20 --output /dev/null --write-out '%{http_code}' https://oc.enjoyapier.cloud/server/catalog.json)" || return 1
  releases_status="$(curl --silent --show-error --max-time 20 --output /dev/null --write-out '%{http_code}' https://oc.enjoyapier.cloud/releases/security-hold-probe)" || return 1
  registry_status="$(curl --silent --show-error --max-time 20 --output /dev/null --write-out '%{http_code}' https://oc.enjoyapier.cloud/v2/security-hold-probe/manifests/latest)" || return 1
  native_bytes_status="$(curl --silent --show-error --max-time 20 --output /dev/null --write-out '%{http_code}' https://oc.enjoyapier.cloud/downloads/oc/security-hold/probe.zip)" || return 1
  desktop_release_status="$(curl --silent --show-error --max-time 20 --output /dev/null --write-out '%{http_code}' https://oc.enjoyapier.cloud/downloads/release.json)" || return 1
  desktop_signature_status="$(curl --silent --show-error --max-time 20 --output /dev/null --write-out '%{http_code}' https://oc.enjoyapier.cloud/downloads/release.json.sig)" || return 1
  autopilot_installer="$(curl --fail --silent --show-error --max-time 20 https://oc.enjoyapier.cloud/autopilot/install.sh)" || return 1
  autopilot_manifest="$(curl --fail --silent --show-error --max-time 20 https://oc.enjoyapier.cloud/autopilot/release.json)" || return 1
  autopilot_archive="$(node -e 'const fs=require("node:fs"),v=JSON.parse(fs.readFileSync(0,"utf8")); const a=v.artifacts?.["linux-x86_64"]; if(v.schema!=="oc.autopilot-native-publication/2" || a?.protection?.proprietary_native!==true || !a.file) process.exit(1); process.stdout.write(a.file)' <<<"$autopilot_manifest")" || return 1
  [[ "$autopilot_archive" =~ ^oc-autopilot-[0-9A-Za-z.-]+-linux-x86_64\.tar\.xz$ ]] || return 1
  autopilot_archive_status="$(curl --silent --show-error --max-time 20 --range 0-0 --output /dev/null --write-out '%{http_code}' "https://oc.enjoyapier.cloud/autopilot/$autopilot_archive")" || return 1

  grep -Fq 'Keep the work.' <<<"$homepage" || return 1
  grep -Fq 'OC / private preview' <<<"$anonymous_homepage" || return 1
  grep -Fq '<title>My OC · ContextOctopus</title>' <<<"$app" || return 1
  [[ "$retired_native_auth" == "308 https://oc.enjoyapier.cloud/account" ]] || return 1
  grep -Fq 'name="oc-build-revision"' <<<"$deep_link" || return 1
  grep -Fq '#!/usr/bin/env bash' <<<"$autopilot_installer" || return 1
  grep -Fq 'python/bin/python3' <<<"$autopilot_installer" || return 1
  grep -Fq 'oc.autopilot-native-publication/2' <<<"$autopilot_manifest" || return 1
  grep -Fq '"proprietary_native": true' <<<"$autopilot_manifest" || return 1
  [[ "$privacy_status" == "200" && "$installer_status" == "200" && "$server_catalog_status" == "200"
    && "$releases_status" == "404" && "$registry_status" == "404" && "$native_bytes_status" == "404"
    && "$desktop_release_status" == "200" && "$desktop_signature_status" == "200"
    && "$autopilot_archive_status" == "206" ]]
}

# `nginx -s reload` returns after signalling the master process. Existing
# workers can still serve a few connections while the new workers take over,
# so a single immediate request can observe the exact pre-change route and
# trigger a false rollback. Require one coherent observation of every route,
# bounded to 30 seconds.
smoke_passed=0
for attempt in $(seq 1 30); do
  if smoke_once; then
    smoke_passed=1
    break
  fi
  sleep 1
done

if [[ "$smoke_passed" -ne 1 ]]; then
  printf 'unified entry smoke diagnostics: homepage=%s anonymous_gate=%s account=%s desktop_auth=%q deep_link=%s privacy=%q installer=%q server_catalog=%q releases=%q registry=%q native_bytes=%q desktop_release=%q desktop_signature=%q autopilot_installer=%s autopilot_manifest=%s autopilot_archive=%q\n' \
    "$(grep -Foc 'Keep the work.' <<<"$homepage")" \
    "$(grep -Foc 'OC / private preview' <<<"$anonymous_homepage")" \
    "$(grep -Foc '<title>My OC · ContextOctopus</title>' <<<"$app")" \
    "$retired_native_auth" \
    "$(grep -Foc 'name="oc-build-revision"' <<<"$deep_link")" \
    "$privacy_status" "$installer_status" "$server_catalog_status" "$releases_status" "$registry_status" "$native_bytes_status" "$desktop_release_status" "$desktop_signature_status" \
    "$(grep -Foc '#!/usr/bin/env bash' <<<"$autopilot_installer")" \
    "$(grep -Foc 'oc.autopilot-native-publication/2' <<<"$autopilot_manifest")" \
    "$autopilot_archive_status" >&2
  false
fi
ROLLBACK_REQUIRED=0
trap - ERR
printf 'unified entry smoke passed: gated website + credential-free machine acquisition + /account + retired /desktop-auth\n'

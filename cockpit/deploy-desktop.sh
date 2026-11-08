#!/usr/bin/env bash
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="${OC_DESKTOP_WEB_ROOT:-/var/www/oc-cockpit-desktop}"
REVISION="${OC_DESKTOP_BUILD_REVISION:-$(date -u +%Y%m%dT%H%M%SZ)}"
VERSION="${OC_DESKTOP_APP_VERSION:-dev}"
ACTIVATE="${OC_DESKTOP_ACTIVATE:-1}"
ALPINE="${OC_DEPLOY_ALPINE_IMAGE:-alpine:3.20}"
SSO="${OC_NEXT_OMNIGENT_SSO_ENABLED:-1}"
STAGE=""

case "$ROOT" in /var/www/oc-cockpit-desktop|/var/www/oc-cockpit-desktop/*) ;; *) echo "unexpected desktop release root" >&2; exit 2;; esac
case "$ROOT" in *'/..'|*'/.'|*'/../'*|*'/./'*|*'//'*) echo "noncanonical desktop release root" >&2; exit 2;; esac
case "$REVISION" in *[!A-Za-z0-9._-]*|'') echo "invalid desktop revision" >&2; exit 2;; esac
case "$ACTIVATE:$SSO" in 0:0|0:1|1:0|1:1) ;; *) echo "activation and SSO must be 0 or 1" >&2; exit 2;; esac
command -v docker >/dev/null 2>&1 || { echo "docker is required" >&2; exit 1; }
STAGE="$(mktemp -d /tmp/oc-cockpit-desktop-build.XXXXXX)"
cleanup() {
  case "$STAGE" in
    /tmp/oc-cockpit-desktop-build.*) rm -rf -- "$STAGE" ;;
    '') ;;
    *) echo "refusing cleanup outside the owned staging directory" >&2 ;;
  esac
}
trap cleanup EXIT

docker build -f "$HERE/desktop/Dockerfile" \
  --build-arg VITE_APP_CHANNEL=next \
  --build-arg VITE_APP_ORIGIN=https://oc.enjoyapier.cloud \
  --build-arg "VITE_APP_VERSION=$VERSION" \
  --build-arg VITE_API_BASE=/api \
  --build-arg "VITE_BUILD_REVISION=$REVISION" \
  --build-arg VITE_OMNIGENT_WORKBENCH_URL=https://studio.enjoyapier.cloud/ \
  --build-arg "VITE_OMNIGENT_SSO_ENABLED=$SSO" \
  -t "oc-cockpit-desktop:$REVISION" "$HERE"
docker run --rm -v "$STAGE:/out" "oc-cockpit-desktop:$REVISION"
test -f "$STAGE/index.html"
grep -Fq 'name="oc-frontend-surface" content="desktop"' "$STAGE/index.html"
grep -Fq '/_oc_desktop/assets/' "$STAGE/index.html"
grep -Fq "content=\"$REVISION\"" "$STAGE/index.html"

docker run --rm -e REVISION="$REVISION" -e ACTIVATE="$ACTIVATE" \
  -v "$STAGE:/source:ro" -v "$ROOT:/target" "$ALPINE" sh -ec '
    test ! -e "/target/releases/$REVISION"
    mkdir -p "/target/releases/$REVISION/assets"
    if test -d /target/current/assets; then
      cp -a /target/current/assets/. "/target/releases/$REVISION/assets/"
    fi
    cp -a /source/. "/target/releases/$REVISION/"
    chown -R 0:0 "/target/releases/$REVISION"
    find "/target/releases/$REVISION" -type d -exec chmod 0755 {} +
    find "/target/releases/$REVISION" -type f -exec chmod 0644 {} +
    cmp /source/index.html "/target/releases/$REVISION/index.html"
    (cd /source && find . -type f -exec sha256sum {} \;) > /tmp/desktop-source.sha256
    (cd "/target/releases/$REVISION" && sha256sum -c /tmp/desktop-source.sha256)
    if test "$ACTIVATE" = 1; then
      ln -sfn "releases/$REVISION" /target/current.next
      mv -Tf /target/current.next /target/current
    fi
  '
printf 'Desktop frontend revision=%s root=%s activate=%s; Web release unchanged\n' "$REVISION" "$ROOT" "$ACTIVATE"

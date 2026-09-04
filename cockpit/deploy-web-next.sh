#!/usr/bin/env bash
# Build and atomically publish only Cockpit Next. Legacy static files and services are untouched.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC="$HERE/web-next-dist"
DST="${OC_NEXT_WEB_ROOT:-/var/www/oc-cockpit-next}"
ALPINE_IMAGE="${OC_DEPLOY_ALPINE_IMAGE:-alpine:3.20}"
REVISION="${OC_NEXT_BUILD_REVISION:-$(date -u +%Y%m%dT%H%M%SZ)}"
APP_VERSION="${OC_NEXT_APP_VERSION:-$(git -C "$HERE/.." describe --tags --abbrev=0 2>/dev/null || printf 'dev')}"
APP_CHANNEL="${OC_NEXT_APP_CHANNEL:-next}"
APP_ORIGIN="${OC_NEXT_APP_ORIGIN:-https://oc-next.enjoyapier.cloud}"
LEGACY_ORIGIN="${OC_NEXT_LEGACY_ORIGIN:-https://oc.enjoyapier.cloud}"
ACTIVATE="${OC_NEXT_ACTIVATE:-1}"
OMNIGENT_SSO_ENABLED="${OC_NEXT_OMNIGENT_SSO_ENABLED:-1}"

case "$REVISION" in
  *[!A-Za-z0-9._-]*|'') echo "invalid OC_NEXT_BUILD_REVISION: $REVISION" >&2; exit 2 ;;
esac
case "$APP_VERSION" in
  v[0-9]*.[0-9]*.[0-9]*) ;;
  dev) ;;
  *) echo "invalid OC_NEXT_APP_VERSION: $APP_VERSION" >&2; exit 2 ;;
esac
case "$DST" in
  /var/www/oc-cockpit-next|/var/www/oc-cockpit-next/*) ;;
  *) echo "refusing unexpected OC_NEXT_WEB_ROOT: $DST" >&2; exit 2 ;;
esac
case "$APP_CHANNEL" in next) ;; *) echo "refusing unexpected OC_NEXT_APP_CHANNEL: $APP_CHANNEL" >&2; exit 2;; esac
case "$ACTIVATE" in 0|1) ;; *) echo "OC_NEXT_ACTIVATE must be 0 or 1" >&2; exit 2;; esac
case "$OMNIGENT_SSO_ENABLED" in 0|1) ;; *) echo "OC_NEXT_OMNIGENT_SSO_ENABLED must be 0 or 1" >&2; exit 2;; esac
case "$APP_ORIGIN|$LEGACY_ORIGIN" in
  https://oc-next.enjoyapier.cloud\|https://oc.enjoyapier.cloud) ;;
  https://oc.enjoyapier.cloud\|https://oc-legacy.enjoyapier.cloud)
    [ "$ACTIVATE" = 0 ] || {
      echo "canonical artifacts must be staged with OC_NEXT_ACTIVATE=0 and activated only by cutover-cockpit-next.sh" >&2
      exit 2
    }
    ;;
  *) echo "refusing unsupported app/Legacy origin pair: $APP_ORIGIN | $LEGACY_ORIGIN" >&2; exit 2;;
esac

can_sudo() {
  command -v sudo >/dev/null 2>&1 && sudo -n true >/dev/null 2>&1
}

command -v docker >/dev/null 2>&1 || { echo "docker is required" >&2; exit 1; }

mkdir -p "$SRC"
docker run --rm -v "$SRC:/target" "$ALPINE_IMAGE" sh -ec \
  'find /target -mindepth 1 -maxdepth 1 -exec rm -rf -- {} +'

docker build \
  -f "$HERE/web-next/Dockerfile" \
  --build-arg "VITE_APP_CHANNEL=$APP_CHANNEL" \
  --build-arg "VITE_APP_ORIGIN=$APP_ORIGIN" \
  --build-arg "VITE_APP_VERSION=$APP_VERSION" \
  --build-arg "VITE_LEGACY_ORIGIN=$LEGACY_ORIGIN" \
  --build-arg VITE_API_BASE=/api \
  --build-arg "VITE_BUILD_REVISION=$REVISION" \
  --build-arg VITE_OMNIGENT_WORKBENCH_URL=https://studio.enjoyapier.cloud/ \
  --build-arg "VITE_OMNIGENT_SSO_ENABLED=$OMNIGENT_SSO_ENABLED" \
  -t "oc-cockpit-web-next:$REVISION" \
  "$HERE"

docker run --rm -v "$SRC:/out" "oc-cockpit-web-next:$REVISION"
[ -f "$SRC/index.html" ] || { echo "web-next build produced no index.html" >&2; exit 1; }

if can_sudo; then
  [ ! -e "$DST/releases/$REVISION" ] || { echo "refusing to overwrite immutable release: $REVISION" >&2; exit 2; }
  sudo mkdir -p "$DST/releases/$REVISION"
  sudo cp -a "$SRC"/. "$DST/releases/$REVISION"/
  sudo chown -R root:root "$DST/releases/$REVISION"
  sudo find "$DST/releases/$REVISION" -type d -exec chmod 755 {} +
  sudo find "$DST/releases/$REVISION" -type f -exec chmod 644 {} +
  if [ "$ACTIVATE" = 1 ]; then
    sudo ln -sfn "releases/$REVISION" "$DST/current.next"
    sudo mv -Tf "$DST/current.next" "$DST/current"
  fi
else
  docker run --rm -e REVISION="$REVISION" -e ACTIVATE="$ACTIVATE" -v "$SRC:/src:ro" -v "$DST:/target" "$ALPINE_IMAGE" sh -ec '
    [ ! -e "/target/releases/$REVISION" ] || { echo "refusing to overwrite immutable release: $REVISION" >&2; exit 2; }
    mkdir -p "/target/releases/$REVISION"
    cp -a /src/. "/target/releases/$REVISION/"
    chown -R 0:0 "/target/releases/$REVISION"
    find "/target/releases/$REVISION" -type d -exec chmod 755 {} +
    find "/target/releases/$REVISION" -type f -exec chmod 644 {} +
    if [ "$ACTIVATE" = 1 ]; then
      ln -sfn "releases/$REVISION" /target/current.next
      mv -Tf /target/current.next /target/current
    fi
  '
fi

SOURCE_SHA="$(sha256sum "$SRC/index.html" | cut -c1-12)"
PUBLISHED_SHA="$(docker run --rm -e REVISION="$REVISION" -v "$DST:/target:ro" "$ALPINE_IMAGE" sh -ec 'sha256sum "/target/releases/$REVISION/index.html" | cut -c1-12')"
[ "$SOURCE_SHA" = "$PUBLISHED_SHA" ] || { echo "published index mismatch" >&2; exit 1; }

if [ "$ACTIVATE" = 1 ]; then
  printf 'Cockpit Next published revision=%s index_sha=%s root=%s/current app_origin=%s legacy_origin=%s\n' \
    "$REVISION" "$SOURCE_SHA" "$DST" "$APP_ORIGIN" "$LEGACY_ORIGIN"
else
  printf 'Cockpit Next staged revision=%s index_sha=%s root=%s/releases/%s app_origin=%s legacy_origin=%s\n' \
    "$REVISION" "$SOURCE_SHA" "$DST" "$REVISION" "$APP_ORIGIN" "$LEGACY_ORIGIN"
fi

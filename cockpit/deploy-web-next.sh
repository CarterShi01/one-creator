#!/usr/bin/env bash
# Build and atomically publish only Cockpit Next. Legacy static files and services are untouched.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC="$HERE/web-next-dist"
DST="${OC_NEXT_WEB_ROOT:-/var/www/oc-cockpit-next}"
ALPINE_IMAGE="${OC_DEPLOY_ALPINE_IMAGE:-alpine:3.20}"
REVISION="${OC_NEXT_BUILD_REVISION:-$(date -u +%Y%m%dT%H%M%SZ)}"

case "$REVISION" in
  *[!A-Za-z0-9._-]*|'') echo "invalid OC_NEXT_BUILD_REVISION: $REVISION" >&2; exit 2 ;;
esac
case "$DST" in
  /var/www/oc-cockpit-next|/var/www/oc-cockpit-next/*) ;;
  *) echo "refusing unexpected OC_NEXT_WEB_ROOT: $DST" >&2; exit 2 ;;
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
  --build-arg VITE_APP_CHANNEL=next \
  --build-arg VITE_APP_ORIGIN=https://oc-next.enjoyapier.cloud \
  --build-arg VITE_LEGACY_ORIGIN=https://oc.enjoyapier.cloud \
  --build-arg VITE_API_BASE=/api \
  --build-arg "VITE_BUILD_REVISION=$REVISION" \
  --build-arg VITE_OMNIGENT_WORKBENCH_URL=https://studio.enjoyapier.cloud/ \
  --build-arg VITE_OMNIGENT_SSO_ENABLED=0 \
  -t "oc-cockpit-web-next:$REVISION" \
  "$HERE"

docker run --rm -v "$SRC:/out" "oc-cockpit-web-next:$REVISION"
[ -f "$SRC/index.html" ] || { echo "web-next build produced no index.html" >&2; exit 1; }

if can_sudo; then
  sudo mkdir -p "$DST/releases/$REVISION"
  sudo cp -a "$SRC"/. "$DST/releases/$REVISION"/
  sudo chown -R root:root "$DST/releases/$REVISION"
  sudo find "$DST/releases/$REVISION" -type d -exec chmod 755 {} +
  sudo find "$DST/releases/$REVISION" -type f -exec chmod 644 {} +
  sudo ln -sfn "releases/$REVISION" "$DST/current.next"
  sudo mv -Tf "$DST/current.next" "$DST/current"
else
  docker run --rm -e REVISION="$REVISION" -v "$SRC:/src:ro" -v "$DST:/target" "$ALPINE_IMAGE" sh -ec '
    mkdir -p "/target/releases/$REVISION"
    cp -a /src/. "/target/releases/$REVISION/"
    chown -R 0:0 "/target/releases/$REVISION"
    find "/target/releases/$REVISION" -type d -exec chmod 755 {} +
    find "/target/releases/$REVISION" -type f -exec chmod 644 {} +
    ln -sfn "releases/$REVISION" /target/current.next
    mv -Tf /target/current.next /target/current
  '
fi

SOURCE_SHA="$(sha256sum "$SRC/index.html" | cut -c1-12)"
PUBLISHED_SHA="$(docker run --rm -v "$DST:/target:ro" "$ALPINE_IMAGE" sh -ec 'sha256sum /target/current/index.html | cut -c1-12')"
[ "$SOURCE_SHA" = "$PUBLISHED_SHA" ] || { echo "published index mismatch" >&2; exit 1; }

printf 'Cockpit Next published revision=%s index_sha=%s root=%s/current\n' "$REVISION" "$SOURCE_SHA" "$DST"

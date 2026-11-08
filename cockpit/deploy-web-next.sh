#!/usr/bin/env bash
# Publish independent Web/Desktop releases under the same OC origin.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC="$HERE/web-next-dist"
DST="${OC_NEXT_WEB_ROOT:-/var/www/oc-cockpit-next}"
ALPINE_IMAGE="${OC_DEPLOY_ALPINE_IMAGE:-alpine:3.20}"
REVISION="${OC_NEXT_BUILD_REVISION:-$(date -u +%Y%m%dT%H%M%SZ)}"
APP_VERSION="${OC_NEXT_APP_VERSION:-$(git -C "$HERE/.." describe --tags --abbrev=0 2>/dev/null || printf 'dev')}"
APP_CHANNEL="${OC_NEXT_APP_CHANNEL:-next}"
APP_ORIGIN="${OC_NEXT_APP_ORIGIN:-https://oc.enjoyapier.cloud}"
ACTIVATE="${OC_NEXT_ACTIVATE:-1}"
OMNIGENT_SSO_ENABLED="${OC_NEXT_OMNIGENT_SSO_ENABLED:-1}"

if [ -n "${OC_HANDBOOK_SOURCE_DIR:-}" ]; then
  HANDBOOK_SOURCE="$OC_HANDBOOK_SOURCE_DIR"
elif [ -f "$HERE/../docs/handbook/README.md" ]; then
  HANDBOOK_SOURCE="$HERE/../docs/handbook"
else
  HANDBOOK_SOURCE="$HERE/.handbook-source"
fi
[ -f "$HANDBOOK_SOURCE/README.md" ] || {
  echo "missing authoritative handbook source: $HANDBOOK_SOURCE/README.md" >&2
  exit 2
}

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
case "$APP_ORIGIN" in
  https://oc.enjoyapier.cloud) ;;
  *) echo "refusing unsupported canonical app origin: $APP_ORIGIN" >&2; exit 2;;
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
  --build-context "handbook=$HANDBOOK_SOURCE" \
  --build-arg "VITE_APP_CHANNEL=$APP_CHANNEL" \
  --build-arg "VITE_APP_ORIGIN=$APP_ORIGIN" \
  --build-arg "VITE_APP_VERSION=$APP_VERSION" \
  --build-arg VITE_API_BASE=/api \
  --build-arg "VITE_BUILD_REVISION=$REVISION" \
  --build-arg VITE_OMNIGENT_WORKBENCH_URL=https://studio.enjoyapier.cloud/ \
  --build-arg "VITE_OMNIGENT_SSO_ENABLED=$OMNIGENT_SSO_ENABLED" \
  -t "oc-cockpit-web-next:$REVISION" \
  "$HERE"

docker run --rm -v "$SRC:/out" "oc-cockpit-web-next:$REVISION"
[ -f "$SRC/index.html" ] || { echo "web-next build produced no index.html" >&2; exit 1; }
[ -f "$SRC/handbook/index.html" ] || { echo "web-next build produced no handbook index" >&2; exit 1; }
[ -f "$SRC/handbook/06-daily-loop.html" ] || { echo "web-next build produced no daily-loop handbook chapter" >&2; exit 1; }
[ -f "$SRC/handbook/manifest.json" ] || { echo "web-next build produced no handbook manifest" >&2; exit 1; }
HANDBOOK_PAGE_COUNT="$(find "$SRC/handbook" -maxdepth 1 -type f -name '*.html' | wc -l | tr -d ' ')"
[ "$HANDBOOK_PAGE_COUNT" = 18 ] || { echo "web-next build produced $HANDBOOK_PAGE_COUNT handbook pages, expected 18" >&2; exit 1; }
if find "$SRC/handbook" -type f -name '*.md' -print -quit | grep -q .; then
  echo "web-next build leaked Markdown source into the public release" >&2
  exit 1
fi
grep -q 'data-oc-handbook="1"' "$SRC/handbook/index.html" || { echo "handbook index has no product marker" >&2; exit 1; }

OC_DESKTOP_BUILD_REVISION="$REVISION" \
OC_DESKTOP_APP_VERSION="$APP_VERSION" \
OC_DESKTOP_ACTIVATE="$ACTIVATE" \
bash "$HERE/deploy-desktop.sh"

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

SOURCE_SHA="$(docker run --rm -v "$SRC:/tree:ro" "$ALPINE_IMAGE" sh -ec 'cd /tree && find . -type f -print | sort | xargs sha256sum | sha256sum | cut -c1-12')"
PUBLISHED_SHA="$(docker run --rm -e REVISION="$REVISION" -v "$DST:/target:ro" "$ALPINE_IMAGE" sh -ec 'cd "/target/releases/$REVISION" && find . -type f -print | sort | xargs sha256sum | sha256sum | cut -c1-12')"
[ "$SOURCE_SHA" = "$PUBLISHED_SHA" ] || { echo "published release tree mismatch" >&2; exit 1; }

if [ "$ACTIVATE" = 1 ]; then
  bash "$HERE/operations/install-cockpit-next-nginx.sh"
  printf 'Cockpit published revision=%s tree_sha=%s root=%s/current app_origin=%s handbook_pages=%s\n' \
    "$REVISION" "$SOURCE_SHA" "$DST" "$APP_ORIGIN" "$HANDBOOK_PAGE_COUNT"
else
  printf 'Cockpit staged revision=%s tree_sha=%s root=%s/releases/%s app_origin=%s handbook_pages=%s\n' \
    "$REVISION" "$SOURCE_SHA" "$DST" "$REVISION" "$APP_ORIGIN" "$HANDBOOK_PAGE_COUNT"
fi

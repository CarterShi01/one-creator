#!/usr/bin/env bash
# Build Cockpit Next locally and publish one immutable release to the public
# edge. This complements deploy-web-next.sh for repositories not checked out on
# the edge host.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
COCKPIT_ROOT="$(cd "$HERE/.." && pwd)"
WEB_ROOT="$COCKPIT_ROOT/web-next"
REPO_ROOT="$(cd "$COCKPIT_ROOT/.." && pwd)"
DEPLOY_HOST="${OC_NEXT_DEPLOY_HOST:-beijing-idea-factory}"
ALPINE_IMAGE="${OC_DEPLOY_ALPINE_IMAGE:-alpine:3.20}"
REVISION="${OC_NEXT_BUILD_REVISION:-$(git -C "$REPO_ROOT" rev-parse --short=8 HEAD)-$(date -u +%Y%m%dT%H%M%SZ)}"
APP_VERSION="${OC_NEXT_APP_VERSION:-$(git -C "$REPO_ROOT" describe --tags --abbrev=0 2>/dev/null || printf 'dev')}"
IMAGE="oc-cockpit-web-next:$REVISION"
LOCAL_STAGE=""
REMOTE_STAGE=""

case "$REVISION" in
  *[!A-Za-z0-9._-]*|'') echo "invalid OC_NEXT_BUILD_REVISION: $REVISION" >&2; exit 2 ;;
esac

command -v npm >/dev/null 2>&1 || { echo "npm is required" >&2; exit 1; }
command -v docker >/dev/null 2>&1 || { echo "docker is required" >&2; exit 1; }
command -v ssh >/dev/null 2>&1 || { echo "ssh is required" >&2; exit 1; }
command -v tar >/dev/null 2>&1 || { echo "tar is required" >&2; exit 1; }

LOCAL_STAGE="$(mktemp -d /tmp/oc-cockpit-next-build.XXXXXX)"
cleanup() {
  if [ -n "$LOCAL_STAGE" ]; then
    find "$LOCAL_STAGE" -mindepth 1 -delete >/dev/null 2>&1 || true
    rmdir "$LOCAL_STAGE" >/dev/null 2>&1 || true
  fi
  if [ -n "$REMOTE_STAGE" ]; then
    ssh "$DEPLOY_HOST" "find '$REMOTE_STAGE' -mindepth 1 -delete && rmdir '$REMOTE_STAGE'" >/dev/null 2>&1 || true
  fi
}
trap cleanup EXIT

npm --prefix "$WEB_ROOT" audit --package-lock-only --audit-level=moderate
docker build \
  -f "$WEB_ROOT/Dockerfile" \
  --build-context "handbook=$REPO_ROOT/docs/handbook" \
  --build-arg VITE_APP_CHANNEL=next \
  --build-arg VITE_APP_ORIGIN=https://oc.enjoyapier.cloud \
  --build-arg "VITE_APP_VERSION=$APP_VERSION" \
  --build-arg VITE_API_BASE=/api \
  --build-arg "VITE_BUILD_REVISION=$REVISION" \
  --build-arg VITE_OMNIGENT_WORKBENCH_URL=https://studio.enjoyapier.cloud/ \
  --build-arg VITE_OMNIGENT_SSO_ENABLED=1 \
  -t "$IMAGE" \
  "$COCKPIT_ROOT"
docker run --rm --user "$(id -u):$(id -g)" -v "$LOCAL_STAGE:/out" "$IMAGE"

test -f "$LOCAL_STAGE/index.html"
test -f "$LOCAL_STAGE/handbook/index.html"
grep -Fq "content=\"$REVISION\"" "$LOCAL_STAGE/index.html"

REMOTE_STAGE="$(ssh "$DEPLOY_HOST" 'mktemp -d /home/deploy/oc-cockpit-next-upload.XXXXXX')"
case "$REMOTE_STAGE" in
  /home/deploy/oc-cockpit-next-upload.*) ;;
  *) echo "unexpected remote staging path: $REMOTE_STAGE" >&2; exit 3 ;;
esac

tar -C "$LOCAL_STAGE" -czf - . | ssh "$DEPLOY_HOST" "tar -xzf - -C '$REMOTE_STAGE'"
ssh "$DEPLOY_HOST" "test -f '$REMOTE_STAGE/index.html' && test -f '$REMOTE_STAGE/handbook/index.html'"

ssh "$DEPLOY_HOST" \
  "docker run --rm -e REVISION='$REVISION' -v '$REMOTE_STAGE:/source:ro' -v /var/www/oc-cockpit-next:/target '$ALPINE_IMAGE' sh -ec '
    test ! -e \"/target/releases/\$REVISION\"
    install -d -m 0755 \"/target/releases/\$REVISION\"
    cp -a /source/. \"/target/releases/\$REVISION/\"
    find \"/target/releases/\$REVISION\" -type d -exec chmod 0755 {} +
    find \"/target/releases/\$REVISION\" -type f -exec chmod 0644 {} +
    ln -sfn \"releases/\$REVISION\" /target/current.next
    mv -Tf /target/current.next /target/current
    test -f /target/current/index.html
  '"

app="$(curl --fail --silent --show-error --max-time 20 https://oc.enjoyapier.cloud/console)"
deep_link="$(curl --fail --silent --show-error --max-time 20 'https://oc.enjoyapier.cloud/?v=map&kind=projects')"
grep -Fq "content=\"$REVISION\"" <<<"$app"
grep -Fq "content=\"$REVISION\"" <<<"$deep_link"
printf 'Cockpit published revision=%s host=%s route=/console\n' "$REVISION" "$DEPLOY_HOST"

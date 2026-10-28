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

case "$REVISION" in
  *[!A-Za-z0-9._-]*|'') echo "invalid OC_NEXT_BUILD_REVISION: $REVISION" >&2; exit 2 ;;
esac

command -v npm >/dev/null 2>&1 || { echo "npm is required" >&2; exit 1; }
command -v ssh >/dev/null 2>&1 || { echo "ssh is required" >&2; exit 1; }
command -v tar >/dev/null 2>&1 || { echo "tar is required" >&2; exit 1; }

cd "$WEB_ROOT"
npm ci --ignore-scripts
npm audit --audit-level=moderate
VITE_APP_CHANNEL=next \
VITE_APP_ORIGIN=https://oc.enjoyapier.cloud \
VITE_APP_VERSION="$APP_VERSION" \
VITE_API_BASE=/api \
VITE_BUILD_REVISION="$REVISION" \
VITE_OMNIGENT_WORKBENCH_URL=https://studio.enjoyapier.cloud/ \
VITE_OMNIGENT_SSO_ENABLED=1 \
  npm run build

test -f dist/index.html
test -f dist/handbook/index.html
grep -Fq "content=\"$REVISION\"" dist/index.html

REMOTE_STAGE="$(ssh "$DEPLOY_HOST" 'mktemp -d /home/deploy/oc-cockpit-next-upload.XXXXXX')"
case "$REMOTE_STAGE" in
  /home/deploy/oc-cockpit-next-upload.*) ;;
  *) echo "unexpected remote staging path: $REMOTE_STAGE" >&2; exit 3 ;;
esac

cleanup() {
  ssh "$DEPLOY_HOST" "find '$REMOTE_STAGE' -mindepth 1 -delete && rmdir '$REMOTE_STAGE'" >/dev/null 2>&1 || true
}
trap cleanup EXIT

tar -C dist -czf - . | ssh "$DEPLOY_HOST" "tar -xzf - -C '$REMOTE_STAGE'"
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

app="$(curl --fail --silent --show-error --max-time 20 https://oc.enjoyapier.cloud/app)"
deep_link="$(curl --fail --silent --show-error --max-time 20 'https://oc.enjoyapier.cloud/?v=map&kind=projects')"
grep -Fq "content=\"$REVISION\"" <<<"$app"
grep -Fq "content=\"$REVISION\"" <<<"$deep_link"
printf 'Cockpit published revision=%s host=%s route=/app\n' "$REVISION" "$DEPLOY_HOST"

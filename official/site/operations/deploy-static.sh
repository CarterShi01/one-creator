#!/usr/bin/env bash
# Build and publish one immutable ContextOctopus website release.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEPLOY_HOST="${CONTEXTOCTOPUS_DEPLOY_HOST:-beijing-idea-factory}"
ALPINE_IMAGE="${CONTEXTOCTOPUS_ALPINE_IMAGE:-alpine:3.20}"
RELEASE_ID="${CONTEXTOCTOPUS_RELEASE_ID:-$(date -u +%Y%m%dT%H%M%SZ)-$(git -C "$HERE" rev-parse --short=12 HEAD)}"
WEBSITE_BASE_PATH="${VITE_BASE_PATH:-/contextoctopus/}"
WEBSITE_SOCIAL_IMAGE_URL="${VITE_SOCIAL_IMAGE_URL:-https://oc.enjoyapier.cloud/social-card.png}"

case "$RELEASE_ID" in
  *[!A-Za-z0-9._-]*|'') echo "invalid release id: $RELEASE_ID" >&2; exit 2 ;;
esac

command -v npm >/dev/null 2>&1 || { echo "npm is required" >&2; exit 1; }
command -v ssh >/dev/null 2>&1 || { echo "ssh is required" >&2; exit 1; }
command -v rsync >/dev/null 2>&1 || { echo "rsync is required" >&2; exit 1; }

# The private release route can be bandwidth constrained.  Keep the transport
# alive and retain verified partial files so a transient disconnect never
# restarts a large Windows installer from byte zero.
SSH_ARGS=(-o ServerAliveInterval=15 -o ServerAliveCountMax=20)
RSYNC_RSH="ssh -o ServerAliveInterval=15 -o ServerAliveCountMax=20"

cd "$HERE"
npm ci --ignore-scripts
npm run audit:release
OC_DOWNLOADS_REQUIRED="${OC_DOWNLOADS_REQUIRED:-1}" VITE_BASE_PATH="$WEBSITE_BASE_PATH" VITE_SOCIAL_IMAGE_URL="$WEBSITE_SOCIAL_IMAGE_URL" npm run build
npm run check:unified
test -f dist/index.html
test -f dist/account.html
test -f dist/privacy.html
test -f dist/preview-access.html
test -f dist/preview-access.js

REMOTE_STAGE="$(ssh "${SSH_ARGS[@]}" "$DEPLOY_HOST" 'mktemp -d /home/deploy/contextoctopus-upload.XXXXXX')"
case "$REMOTE_STAGE" in
  /home/deploy/contextoctopus-upload.*) ;;
  *) echo "unexpected remote staging path: $REMOTE_STAGE" >&2; exit 3 ;;
esac

cleanup() {
  ssh "${SSH_ARGS[@]}" "$DEPLOY_HOST" "find '$REMOTE_STAGE' -mindepth 1 -delete && rmdir '$REMOTE_STAGE'" >/dev/null 2>&1 || true
}
trap cleanup EXIT

uploaded=0
for attempt in 1 2 3 4 5; do
  if rsync -a --partial --append-verify --timeout=300 -e "$RSYNC_RSH" \
      dist/ "$DEPLOY_HOST:$REMOTE_STAGE/"; then
    uploaded=1
    break
  fi
  echo "website upload interrupted; resuming ($attempt/5)" >&2
done
test "$uploaded" = 1 || { echo "website upload did not complete" >&2; exit 4; }
ssh "${SSH_ARGS[@]}" "$DEPLOY_HOST" "test -f '$REMOTE_STAGE/index.html' && test -f '$REMOTE_STAGE/account.html' && test -f '$REMOTE_STAGE/privacy.html' && test -f '$REMOTE_STAGE/preview-access.html' && test -f '$REMOTE_STAGE/preview-access.js'"

ssh "${SSH_ARGS[@]}" "$DEPLOY_HOST" \
  "docker run --rm -e RELEASE_ID='$RELEASE_ID' -v '$REMOTE_STAGE:/source:ro' -v /var/www/contextoctopus:/target '$ALPINE_IMAGE' sh -ec '
    install -d -m 0755 /target/releases
    test ! -e \"/target/releases/\$RELEASE_ID\"
    install -d -m 0755 \"/target/releases/\$RELEASE_ID\"
    cp -a /source/. \"/target/releases/\$RELEASE_ID/\"
    find \"/target/releases/\$RELEASE_ID\" -type d -exec chmod 0755 {} +
    find \"/target/releases/\$RELEASE_ID\" -type f -exec chmod 0644 {} +
    ln -sfn \"releases/\$RELEASE_ID\" /target/current
    test -f /target/current/index.html
  '"

printf 'published release %s on %s\n' "$RELEASE_ID" "$DEPLOY_HOST"

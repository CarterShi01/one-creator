#!/usr/bin/env bash
# Independent preview release. It never deploys Legacy, restarts Panel/Gateway, or pulls Git.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BEIJING_HOST="${OC_COCKPIT_SSH_HOST:-beijing-idea-factory}"
REMOTE_APP_DIR="${OC_COCKPIT_REMOTE_APP_DIR:-/home/deploy/oc-cockpit}"
REVISION="${OC_NEXT_BUILD_REVISION:-$(git -C "$ROOT" rev-parse --short HEAD)-m1}"
APP_VERSION="${OC_NEXT_APP_VERSION:-$(git -C "$ROOT" describe --tags --abbrev=0 2>/dev/null || printf 'dev')}"

need() { command -v "$1" >/dev/null 2>&1 || { echo "missing command: $1" >&2; exit 1; }; }
need npm
need rsync
need ssh
need curl

cleanup_npm_cache() {
  case "${NEXT_NPM_CACHE:-}" in
    /tmp/oc-next-npm.*) find "$NEXT_NPM_CACHE" -depth -delete 2>/dev/null || true ;;
  esac
}

if [ "${OC_NEXT_SKIP_LOCAL_VERIFY:-0}" != "1" ]; then
  printf '\n== verify Cockpit Next ==\n'
  NEXT_NPM_CACHE="$(mktemp -d /tmp/oc-next-npm.XXXXXX)"
  trap cleanup_npm_cache EXIT
  npm --prefix "$ROOT/cockpit/web-next" ci --install-strategy=shallow --ignore-scripts --cache "$NEXT_NPM_CACHE"
  cleanup_npm_cache
  NEXT_NPM_CACHE=""
  trap - EXIT
  npm --prefix "$ROOT/cockpit/web-next" run verify
else
  printf '\n== local verification explicitly skipped; use only after the same revision passed verify ==\n'
fi

printf '\n== sync isolated Next payload ==\n'
ssh -o BatchMode=yes -o ConnectTimeout=8 "$BEIJING_HOST" "mkdir -p '$REMOTE_APP_DIR/contract' '$REMOTE_APP_DIR/frontend-core' '$REMOTE_APP_DIR/web-next' '$REMOTE_APP_DIR/operations'"
rsync -az --delete \
  -e "ssh -o BatchMode=yes -o ConnectTimeout=8" \
  "$ROOT/cockpit/contract/" "$BEIJING_HOST:$REMOTE_APP_DIR/contract/"
rsync -az --delete \
  -e "ssh -o BatchMode=yes -o ConnectTimeout=8" \
  "$ROOT/cockpit/frontend-core/" "$BEIJING_HOST:$REMOTE_APP_DIR/frontend-core/"
rsync -az --delete \
  -e "ssh -o BatchMode=yes -o ConnectTimeout=8" \
  --exclude node_modules/ --exclude dist/ --exclude storybook-static/ --exclude test-results/ --exclude playwright-report/ \
  "$ROOT/cockpit/web-next/" "$BEIJING_HOST:$REMOTE_APP_DIR/web-next/"
rsync -az -e "ssh -o BatchMode=yes -o ConnectTimeout=8" \
  "$ROOT/cockpit/deploy-web-next.sh" "$BEIJING_HOST:$REMOTE_APP_DIR/deploy-web-next.sh"
rsync -az -e "ssh -o BatchMode=yes -o ConnectTimeout=8" \
  "$ROOT/cockpit/operations/cockpit-next.nginx.conf.example" \
  "$ROOT/cockpit/operations/cockpit-next.nginx.tls.conf.example" \
  "$ROOT/cockpit/operations/oc-cockpit-next-app.conf" \
  "$ROOT/cockpit/operations/oc-device-setup.conf" \
  "$ROOT/cockpit/operations/install-cockpit-next-nginx.sh" \
  "$BEIJING_HOST:$REMOTE_APP_DIR/operations/"

printf '\n== publish only /var/www/oc-cockpit-next ==\n'
ssh -o BatchMode=yes -o ConnectTimeout=8 "$BEIJING_HOST" \
  "cd '$REMOTE_APP_DIR' && OC_NEXT_BUILD_REVISION='$REVISION' OC_NEXT_APP_VERSION='$APP_VERSION' bash deploy-web-next.sh"

if [ "${OC_NEXT_INSTALL_NGINX:-0}" = "1" ]; then
  printf '\n== first-install oc-next nginx + TLS ==\n'
  ssh -o BatchMode=yes -o ConnectTimeout=8 "$BEIJING_HOST" \
    "cd '$REMOTE_APP_DIR' && bash operations/install-cockpit-next-nginx.sh"
fi

printf '\n== public smoke ==\n'
curl -fsS https://oc-next.enjoyapier.cloud/ | grep -q 'Cockpit Next'
curl -fsS https://oc-next.enjoyapier.cloud/ | grep -q "oc-build-revision.*$REVISION"
curl -fsS https://oc-next.enjoyapier.cloud/api/health | grep -q '"ok":true'
curl -fsS 'https://oc-next.enjoyapier.cloud/non-existent-spa-route?x=1' | grep -q 'Cockpit Next'
printf 'Cockpit Next released revision=%s origin=https://oc-next.enjoyapier.cloud/\n' "$REVISION"

#!/usr/bin/env bash
# release-remote.sh — deploy the synced cockpit workspace on the Beijing host.
#
# This script runs as the unprivileged `deploy` user inside
# /home/deploy/oc-cockpit after the core machine has rsynced the current
# `one-creator/cockpit/` tree into place.
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
COMPOSE=(docker compose)

log() {
  printf '\n== %s ==\n' "$*"
}

die() {
  printf 'ERROR: %s\n' "$*" >&2
  exit 1
}

need() {
  command -v "$1" >/dev/null 2>&1 || die "missing command: $1"
}

expect_code() {
  local want="$1" url="$2" method="${3:-GET}" got
  got="$(curl -sS -o /dev/null -w '%{http_code}' -X "$method" "$url")"
  [ "$got" = "$want" ] || die "$url returned $got, expected $want"
  printf '✓ %s %s -> %s\n' "$method" "$url" "$got"
}

wait_body() {
  local url="$1" body attempt
  for attempt in $(seq 1 20); do
    if body="$(curl -fsS "$url" 2>/dev/null)"; then
      printf '%s' "$body"
      return 0
    fi
    sleep 1
  done
  die "$url did not become ready after 20 seconds"
}

expect_compressed_asset() {
  local index asset encoding
  index="$(curl -fsS https://oc.enjoyapier.cloud/app)"
  asset="$(printf '%s' "$index" | grep -oE '/assets/[^" ]+\.js' | head -1)"
  [ -n "$asset" ] || die "public index has no JavaScript asset"
  encoding="$(curl -fsSI -H 'Accept-Encoding: gzip' "https://oc.enjoyapier.cloud$asset" | tr -d '\r' | awk -F': ' 'tolower($1)=="content-encoding" {print tolower($2)}')"
  [ "$encoding" = "gzip" ] || die "public JavaScript is not compressed (content-encoding=${encoding:-missing})"
  printf '✓ public JavaScript compression -> gzip (%s)\n' "$asset"
}

need docker
need curl
need python3
need sha256sum

cd "$APP_DIR"
[ -f .env ] || die "missing $APP_DIR/.env"
[ -x deploy-web-next.sh ] || die "missing executable deploy-web-next.sh"

# Home is official control-plane state, not a build artifact. Keep it private,
# durable across rsync releases, and writable only by the matching unprivileged
# host/container uid. Refuse a surprising owner instead of weakening modes.
if [ ! -d home-state ]; then
  install -d -m 0700 home-state
fi
[ "$(stat -c '%u' home-state)" = "$(id -u)" ] || die "home-state must be owned by the deploy user"
chmod 0700 home-state

log "preflight"
mapfile -t RUNTIME_SERVICES < <("${COMPOSE[@]}" config --services | grep -E '^(tailscale|tailscale-panel|gateway|panel)$' || true)
[ "${#RUNTIME_SERVICES[@]}" -gt 0 ] || die "no runtime services resolved from compose config"
printf 'runtime services: %s\n' "${RUNTIME_SERVICES[*]}"

log "build and publish canonical web"
export OC_HANDBOOK_SOURCE_DIR="${OC_HANDBOOK_SOURCE_DIR:-$APP_DIR/.handbook-source}"
[ -f "$OC_HANDBOOK_SOURCE_DIR/README.md" ] || die "missing authoritative handbook source at $OC_HANDBOOK_SOURCE_DIR"
bash deploy-web-next.sh

log "recreate runtime services"
# Tailscale auth keys may be one-shot. Their long-lived identity lives in the
# sidecar state directory, so a routine application release must not destroy
# or recreate either network namespace. Start missing sidecars, then rebuild
# only the stateless application containers against the existing namespaces.
PANEL_NETWORK_MODE="$("${COMPOSE[@]}" config --format json | python3 -c '
import json, sys
print(json.load(sys.stdin)["services"]["panel"]["network_mode"])
')"
SIDECARS=(tailscale)
if [ "$PANEL_NETWORK_MODE" = "service:tailscale-panel" ]; then
  SIDECARS+=(tailscale-panel)
fi
printf 'network sidecars: %s (panel=%s)\n' "${SIDECARS[*]}" "$PANEL_NETWORK_MODE"
# Remove namespace consumers before starting a stopped sidecar. If Panel is
# still holding a stopped tailscale-panel container's network namespace,
# starting the sidecar first leaves it with only `lo` (no Docker eth0) and its
# login fails as "network is down". Application containers are stateless and
# rebuilt below; sidecar identity remains in the mounted state directories.
docker rm -f oc-panel oc-gateway >/dev/null 2>&1 || true
"${COMPOSE[@]}" up -d --no-recreate "${SIDECARS[@]}"
"${COMPOSE[@]}" up -d --build --no-deps gateway panel
"${COMPOSE[@]}" ps

log "local smoke"
gateway="$(wait_body http://127.0.0.1:8790/health)"
[ "$gateway" = "ok" ] || die "gateway health returned: $gateway"
printf '✓ gateway health -> ok\n'
panel="$(wait_body http://127.0.0.1:8787/api/health)"
printf '%s\n' "$panel"
printf '%s\n' "$panel" | grep -q '"ok":true' || die "panel health is not ok"
printf '%s\n' "$panel" | grep -q '"facade"' || die "panel health does not report the OC App facade"
me="$(curl -fsS http://127.0.0.1:8787/api/me)"
printf '%s\n' "$me" | grep -q '"login_required":true' || die "panel login is not required"
printf '%s\n' "$me" | grep -q '"authed":false' || die "anonymous panel request is unexpectedly authenticated"
printf '%s\n' "$me" | grep -q '"bypass":false' || die "panel login bypass is active"
printf '✓ panel login gate -> required, anonymous, no bypass\n'
expect_code 401 "http://127.0.0.1:8790/mcp" POST
homepage="$(curl -fsS https://oc.enjoyapier.cloud/)"
[[ "$homepage" == *"Keep the work."* ]] || die "public root is not the ContextOctopus website"
printf '✓ public root -> ContextOctopus website\n'
expect_compressed_asset
handbook="$(curl -fsS https://oc.enjoyapier.cloud/handbook/)"
printf '%s' "$handbook" | grep -q 'data-oc-handbook="1"' || die "public handbook index has no product marker"
printf '%s' "$handbook" | grep -q '<h1>OC Handbook</h1>' || die "public handbook index has no canonical title"
expect_code 404 "https://oc.enjoyapier.cloud/handbook/__missing-release-page__.html"

log "done"
printf 'released cockpit workspace=%s\n' "$APP_DIR"

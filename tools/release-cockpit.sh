#!/usr/bin/env bash
# release-cockpit.sh — one-command daily release for the public cockpit.
#
# Runs on the core machine. It updates one-creator, refreshes the brain cockpit
# services, syncs `one-creator/cockpit/` to the Beijing deploy workspace, then
# asks the Beijing machine to run its repo-managed release script as `deploy`.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BEIJING_HOST="${OC_COCKPIT_SSH_HOST:-beijing-idea-factory}"
REMOTE_APP_DIR="${OC_COCKPIT_REMOTE_APP_DIR:-/home/deploy/oc-cockpit}"
REMOTE_RELEASE_SCRIPT="${OC_COCKPIT_REMOTE_RELEASE_SCRIPT:-release-remote.sh}"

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

wait_get() {
  local url="$1" label="${2:-$url}" attempts="${3:-20}" delay="${4:-1}" i body
  for ((i = 1; i <= attempts; i++)); do
    if body="$(curl -fsS "$url" 2>/dev/null)"; then
      printf '%s' "$body"
      return 0
    fi
    sleep "$delay"
  done
  die "$label did not become ready after ${attempts}s"
}

need git
need docker
need curl
need ssh
need rsync
need tailscale
need python3

cd "$ROOT"

log "preflight"
[ -z "$(git status --porcelain)" ] || {
  git status --short
  die "working tree is dirty; commit/stash before release"
}
git fetch origin
git pull --ff-only
printf 'one-creator=%s\n' "$(git rev-parse --short HEAD)"

log "core static gates"
bash tools/verification/agent-interface-gate.sh offline

log "refresh brain cockpit services"
# ⚠️ 2026-08-06:此前这里是 `up -d brain-mcp brain-mcp-orchestrator` —— 而 `brain-mcp`
#    这个服务已在 4eb22cd(退役 :8930)里删掉。`set -euo pipefail` + `no such service`
#    = **座舱发版从那天起就死在这一步**,而且没人发现(那次退役已经在 selftest_mounts
#    里留过同一个陈引用,修了那处、漏了这处)。
#    座舱面的两个 brain 服务是 orchestrator(:8932)与 cockpit-bot(:8933)。
docker compose up -d brain-mcp-orchestrator brain-mcp-cockpit-bot
docker compose restart brain-mcp-orchestrator brain-mcp-cockpit-bot

log "refresh hand bundles"
python3 distribution/package/build_release.py
test -f distribution/.gen/releases/claude-code.tar.gz || die "missing claude-code release"
test -f distribution/.gen/releases/codex.tar.gz || die "missing codex release"
test -f distribution/.gen/releases/hermes.tar.gz || die "missing hermes release"
ls -la distribution/.gen/releases/

log "core health"
TS_IP="$(tailscale ip -4 | head -n 1)"
[ -n "$TS_IP" ] || die "tailscale ip -4 returned no IPv4 address"
wait_get "http://$TS_IP:8932/cockpit/health" "cockpit health"
printf '\n'
wait_get "http://$TS_IP:8932/admission" "admission endpoint" | grep -q '"keys"' || die "admission endpoint did not return keys"
expect_code 200 "http://$TS_IP:8932/bundle/cc"
snapshot="$(wait_get "http://$TS_IP:8932/cockpit/snapshot" "cockpit snapshot")"
printf '%s' "${snapshot:0:200}"
printf '\n'

log "sync cockpit payload to Beijing"
ssh -o BatchMode=yes -o ConnectTimeout=8 "$BEIJING_HOST" "mkdir -p '$REMOTE_APP_DIR'"
rsync -az --delete \
  -e "ssh -o BatchMode=yes -o ConnectTimeout=8" \
  --exclude '.git/' \
  --exclude '.env' \
  --exclude '.env.local' \
  --exclude '.env.backup-*' \
  --exclude 'docker-compose.override.yml' \
  --exclude 'tailscale-state/' \
  --exclude 'tailscale-panel-state/' \
  --exclude 'web-dist/' \
  "$ROOT/cockpit/" "$BEIJING_HOST:$REMOTE_APP_DIR/"

log "release Beijing gateway"
ssh -o BatchMode=yes -o ConnectTimeout=8 "$BEIJING_HOST" "cd '$REMOTE_APP_DIR' && bash '$REMOTE_RELEASE_SCRIPT'"

log "public smoke"
expect_code 200 "https://oc.enjoyapier.cloud"
panel="$(curl -fsS https://oc.enjoyapier.cloud/api/health)"
printf '%s\n' "$panel"
printf '%s\n' "$panel" | grep -q '"dev":false' || die "panel health is not dev:false"
printf '%s\n' "$panel" | grep -q '"login_bypass":false' || die "panel login_bypass is not false"
gateway="$(curl -fsS https://mcp.enjoyapier.cloud/health)"
[ "$gateway" = "ok" ] || die "gateway health returned: $gateway"
printf '✓ gateway health -> ok\n'
expect_code 401 "https://mcp.enjoyapier.cloud/mcp" POST
curl -fsS https://oc.enjoyapier.cloud/ | grep -o 'assets/[^"]*\.js' | sed -n '1,3p'

log "done"
printf 'released cockpit with one-creator=%s\n' "$(git rev-parse --short HEAD)"

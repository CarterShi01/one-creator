#!/usr/bin/env bash
# release-cockpit.sh — one-command daily release for the public cockpit.
#
# Runs on the core machine. It updates one-creator, refreshes the OC App/Cockpit
# services, syncs `one-creator/cockpit/` to the Beijing deploy workspace, then
# asks the Beijing machine to run its repo-managed release script as `deploy`.
# Full serial verification is opt-in: pass --verify when it is explicitly wanted.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BEIJING_HOST="${OC_COCKPIT_SSH_HOST:-beijing-idea-factory}"
REMOTE_APP_DIR="${OC_COCKPIT_REMOTE_APP_DIR:-/home/deploy/oc-cockpit}"
REMOTE_RELEASE_SCRIPT="${OC_COCKPIT_REMOTE_RELEASE_SCRIPT:-release-remote.sh}"
REMOTE_RELEASE_DIR="${OC_COCKPIT_REMOTE_RELEASE_DIR:-$REMOTE_APP_DIR/.release-host}"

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

dotenv_value() {
  python3 - "$ROOT/.env" "$1" <<'PY'
import sys
from pathlib import Path

path, wanted = Path(sys.argv[1]), sys.argv[2]
if not path.is_file():
    raise SystemExit(0)
for raw in path.read_text(encoding="utf-8").splitlines():
    line = raw.strip()
    if not line or line.startswith("#") or "=" not in line:
        continue
    key, value = line.split("=", 1)
    if key.strip() == wanted:
        print(value.strip())
        break
PY
}

load_required_env() {
  local name="$1" value="${!1:-}"
  if [ -z "$value" ]; then
    value="$(dotenv_value "$name")"
  fi
  [ -n "$value" ] || die "$name is required (environment or $ROOT/.env)"
  printf -v "$name" '%s' "$value"
  export "$name"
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

wait_auth_get() {
  local token="$1" url="$2" label="${3:-$url}" attempts="${4:-30}" delay="${5:-1}" i
  for ((i = 1; i <= attempts; i++)); do
    if curl -fsS -H "Authorization: Bearer $token" "$url" >/dev/null 2>&1; then
      printf '✓ %s ready\n' "$label"
      return 0
    fi
    sleep "$delay"
  done
  die "$label did not become ready after $((attempts * delay))s"
}

wait_container_healthy() {
  local container="$1" label="${2:-$container}" attempts="${3:-30}" delay="${4:-1}" i state
  for ((i = 1; i <= attempts; i++)); do
    state="$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$container" 2>/dev/null || true)"
    if [ "$state" = "healthy" ] || [ "$state" = "running" ]; then
      printf '✓ %s ready\n' "$label"
      return 0
    fi
    sleep "$delay"
  done
  die "$label did not become healthy after $((attempts * delay))s"
}

cleanup_hermes_package() {
  case "${HERMES_PACKAGE_DIR:-}" in
    /tmp/oc-hermes-release.*) rm -rf -- "$HERMES_PACKAGE_DIR" ;;
  esac
}

VERIFY=0
case "${1:-}" in
  "") ;;
  --verify) VERIFY=1 ;;
  -h|--help)
    printf 'usage: %s [--verify]\n' "$0"
    printf '  --verify  run the full serial release verification before publishing\n'
    exit 0
    ;;
  *) die "unknown argument: $1 (expected --verify)" ;;
esac
[ "$#" -le 1 ] || die "too many arguments (expected only --verify)"

need git
need docker
need curl
need ssh
need rsync
need tailscale
need python3
need uv
need tar

cd "$ROOT"

log "preflight"
[ -z "$(git status --porcelain)" ] || {
  git status --short
  die "working tree is dirty; commit/stash before release"
}
git fetch origin
git pull --ff-only
printf 'one-creator=%s\n' "$(git rev-parse --short HEAD)"

load_required_env OC_COCKPIT_TOKEN
load_required_env OC_ACCOUNT_OWNER_ID
load_required_env OC_ACCOUNT_SESSION_SECRET
load_required_env OC_KANBOARD_API_TOKEN
load_required_env OC_APP_PUBLIC_URL
load_required_env OC_STORAGE_ROOT

# Use the repository-locked Contexture source for every release-time OC App
# import.  The developer virtualenv may contain an older compatible package,
# but release composition must match the source lock used by builds and gates.
CONTEXTURE_SRC="$(uv run python ops/source_manager.py path --id contexture)"
[ -f "$CONTEXTURE_SRC/contexture/__init__.py" ] || \
  die "locked Contexture source is unavailable: $CONTEXTURE_SRC"
export PYTHONPATH="$CONTEXTURE_SRC${PYTHONPATH:+:$PYTHONPATH}"

if [ "$VERIFY" = 1 ]; then
  log "full serial verification (--verify)"
  export OC_SYSTEM_E2E_STARTUP_TIMEOUT_MS="${OC_SYSTEM_E2E_STARTUP_TIMEOUT_MS:-600000}"
  # The release host is shared and the disposable Prefect authority uses
  # SQLite. Serialize its flow work by default so the gate measures product
  # behavior instead of creating avoidable SQLite writer contention.
  export OC_SYSTEM_E2E_AUTOMATION_CONCURRENCY="${OC_SYSTEM_E2E_AUTOMATION_CONCURRENCY:-1}"
  # Offline checks require a configured root to compile the OC App, but must
  # never inherit live data. Supply one fresh, fully initialized root for this
  # gate; individual tests can still create narrower fixtures within it.
  OFFLINE_GATE_STORAGE_ROOT="$(mktemp -d /tmp/oc-release-offline-gate.XXXXXX)"
  OC_STORAGE_ROOT="$OFFLINE_GATE_STORAGE_ROOT" uv run python - <<'PY'
from storage.activation import (
    CONTEXT_FILES_SCOPE, MEMORY_WORK_SCOPE, OBJECT_DB_SCOPE, OC_CORE_SCOPE,
    PROVIDER_HERMES_SCOPE, activate_scope,
)
from oc_app.bootstrap.storage import storage_runtime

for scope in (
    CONTEXT_FILES_SCOPE, MEMORY_WORK_SCOPE, OBJECT_DB_SCOPE, OC_CORE_SCOPE,
    PROVIDER_HERMES_SCOPE,
):
    activate_scope(scope, mode="fresh", source_digest="release-offline-gate")
storage_runtime().initialize()
PY
  OC_STORAGE_ROOT="$OFFLINE_GATE_STORAGE_ROOT" uv run python tools/verification/agent_interface_gate.py offline
else
  log "verification skipped (pass --verify to run full serial gates)"
fi

log "refresh hand bundles"
uv run python distribution/package/build_release.py
test -f distribution/.gen/releases/claude-code.tar.gz || die "missing claude-code release"
test -f distribution/.gen/releases/codex.tar.gz || die "missing codex release"
test -f distribution/.gen/releases/hermes.tar.gz || die "missing hermes release"
ls -la distribution/.gen/releases/

log "apply Hermes provider profiles"
STORAGE_ROOT="$OC_STORAGE_ROOT"
case "$STORAGE_ROOT" in /*) ;; *) STORAGE_ROOT="$ROOT/$STORAGE_ROOT" ;; esac
HERMES_ROOT="$STORAGE_ROOT/providers/hermes/home"
[ -d "$HERMES_ROOT/profiles" ] || die "Hermes provider home not found: $HERMES_ROOT"
HERMES_PACKAGE_DIR="$(mktemp -d /tmp/oc-hermes-release.XXXXXX)"
trap cleanup_hermes_package EXIT
tar -xzf distribution/.gen/releases/hermes.tar.gz -C "$HERMES_PACKAGE_DIR"
uv run python "$HERMES_PACKAGE_DIR/apply.py" \
  --root "$HERMES_ROOT" \
  --state "$HERMES_ROOT/.oc/installations/one-creator.json" \
  --native-mode skip --adopt
cleanup_hermes_package
HERMES_PACKAGE_DIR=""
trap - EXIT

OC_STORAGE_ROOT="$STORAGE_ROOT" uv run python - <<'PY'
import os
from oc_app.bootstrap.services import OneCreatorChannels
from oc_app.modules.account.adapters import credentials

# The credential adapter resolves the owner's visible projects through the
# injected ProjectAPI.  A standalone release process must compose that port
# before registering the provisioned Hand token, just like the OC App host.
channels = OneCreatorChannels(
    principal=os.environ["OC_ACCOUNT_OWNER_ID"],
    founder=True,
)
channels.account_store.adapter(credentials).register_provisioned(
    os.environ["OC_COCKPIT_TOKEN"],
    label="founder-bootstrap",
    owner=os.environ["OC_ACCOUNT_OWNER_ID"],
    engine="hermes",
)
print("Account Hand credential registered (hash only)")
PY

log "refresh OC App, task automation, and provider runtimes"
# The automation image embeds the storage migration registry.  Rebuild it
# before starting the worker so a schema upgrade cannot leave an older image
# rejecting the newly registered migration as unknown.
docker compose build oc-work-automation
# Cron parks its OC MCP connection after bounded startup failures. Keep it
# stopped while the facade is replaced, then start it only after OC App has
# passed authenticated readiness below.
docker compose stop cron-hermes
docker compose up -d omnigent-postgres omnigent-server oc-prefect oc-work-automation hermes-agent oc-app otel-ingest
docker compose restart omnigent-server oc-work-automation hermes-agent oc-app otel-ingest

log "core health"
TS_IP="$(tailscale ip -4 | head -n 1)"
[ -n "$TS_IP" ] || die "tailscale ip -4 returned no IPv4 address"
wait_get "http://$TS_IP:8932/health/live" "OC App" 120 1 >/dev/null
wait_get "http://$TS_IP:8932/admission" "Account admission endpoint" | grep -q '"principals"' || die "admission endpoint did not return principals"
expect_code 200 "http://$TS_IP:8932/oc"
wait_auth_get "$OC_COCKPIT_TOKEN" "http://$TS_IP:8932/v1/projects" "OC App authenticated HTTP API"
projects="$(curl -fsS \
  -H "Authorization: Bearer $OC_COCKPIT_TOKEN" \
  "http://$TS_IP:8932/v1/projects")"
printf '%s' "${projects:0:200}"
printf '\n'
wait_container_healthy oc-work-automation "Work automation" 120 1
wait_container_healthy oc-otel-ingest "Telemetry ingest" 120 1
docker compose up -d cron-hermes
wait_container_healthy oc-cron-hermes "Cron Hermes" 120 1

# Provider config is read at Hermes process startup. Restart only after OC App
# is healthy so the resident's endpoint/auth mapping takes effect immediately.
docker compose restart hermes-agent
wait_container_healthy oc-hermes-agent "Resident Hermes" 120 1

log "retire superseded standalone Hosts"
for legacy in oc-brain-mcp-orchestrator oc-brain-mcp-cockpit-bot oc-hermes-cockpit; do
  if docker container inspect "$legacy" >/dev/null 2>&1; then
    docker rm -f "$legacy" >/dev/null
    printf '✓ removed %s\n' "$legacy"
  fi
done
printf '✓ OC App single facade active on :8932\n'

log "sync cockpit payload to Beijing"
ssh -o BatchMode=yes -o ConnectTimeout=8 "$BEIJING_HOST" "mkdir -p '$REMOTE_APP_DIR' '$REMOTE_RELEASE_DIR'"
rsync -az --delete \
  -e "ssh -o BatchMode=yes -o ConnectTimeout=8" \
  --exclude '.git/' \
  --exclude '.env' \
  --exclude '.env.local' \
  --exclude '.env.backup-*' \
  --exclude 'docker-compose.override.yml' \
  --exclude 'tailscale-state/' \
  --exclude 'tailscale-panel-state/' \
  --exclude 'home-state/' \
  --exclude 'web-next-dist/' \
  --exclude 'web-dist/' \
  --exclude 'web/' \
  --exclude 'node_modules/' \
  --exclude 'dist/' \
  --exclude 'storybook-static/' \
  --exclude 'test-results/' \
  --exclude 'output/' \
  --exclude '.handbook-source/' \
  --exclude '.release-host/' \
  "$ROOT/cockpit/" "$BEIJING_HOST:$REMOTE_APP_DIR/"

rsync -az --delete \
  -e "ssh -o BatchMode=yes -o ConnectTimeout=8" \
  "$ROOT/docs/handbook/" "$BEIJING_HOST:$REMOTE_APP_DIR/.handbook-source/"

rsync -az \
  -e "ssh -o BatchMode=yes -o ConnectTimeout=8" \
  "$ROOT/deployment/release-host/oc.enjoyapier.cloud.nginx.conf" \
  "$BEIJING_HOST:$REMOTE_RELEASE_DIR/oc.enjoyapier.cloud.nginx.conf"

log "release Beijing gateway"
ssh -o BatchMode=yes -o ConnectTimeout=8 "$BEIJING_HOST" \
  "cd '$REMOTE_APP_DIR' && OC_RELEASE_NGINX_SOURCE='$REMOTE_RELEASE_DIR/oc.enjoyapier.cloud.nginx.conf' bash '$REMOTE_RELEASE_SCRIPT'"

log "public smoke"
expect_code 200 "https://oc.enjoyapier.cloud"
panel="$(curl -fsS https://oc.enjoyapier.cloud/api/health)"
printf '%s\n' "$panel"
printf '%s\n' "$panel" | grep -q '"facade"' || die "panel health did not report its OC App facade"
gateway="$(curl -fsS https://mcp.enjoyapier.cloud/health)"
[ "$gateway" = "ok" ] || die "gateway health returned: $gateway"
printf '✓ gateway health -> ok\n'
expect_code 401 "https://mcp.enjoyapier.cloud/mcp" POST
handbook="$(curl -fsS https://oc.enjoyapier.cloud/handbook/)"
printf '%s' "$handbook" | grep -q 'data-oc-handbook="1"' || die "public handbook index has no product marker"
printf '%s' "$handbook" | grep -q '<h1>OC Handbook</h1>' || die "public handbook index has no canonical title"
expect_code 404 "https://oc.enjoyapier.cloud/handbook/__missing-release-page__.html"
curl -fsS https://oc.enjoyapier.cloud/ | grep -o 'assets/[^"]*\.js' | sed -n '1,3p'

log "done"
printf 'released cockpit with one-creator=%s\n' "$(git rev-parse --short HEAD)"

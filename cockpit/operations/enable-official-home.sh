#!/usr/bin/env bash
# Enable official Home on the existing public Panel with exact backup and rollback.
set -Eeuo pipefail
umask 077

die() {
  printf 'ContextOctopus official Home enablement: %s\n' "$*" >&2
  exit 1
}

[[ "${CONTEXTOCTOPUS_ENABLE_OFFICIAL_HOME:-}" == YES ]] || \
  die 'set CONTEXTOCTOPUS_ENABLE_OFFICIAL_HOME=YES for this production mutation'

deploy_host="${CONTEXTOCTOPUS_DEPLOY_HOST:-beijing-idea-factory}"
command -v ssh >/dev/null 2>&1 || die 'ssh is required'
command -v curl >/dev/null 2>&1 || die 'curl is required'

remote_receipt="$(ssh "$deploy_host" bash -s <<'REMOTE_SCRIPT'
set -Eeuo pipefail
umask 077

root=/home/deploy/oc-cockpit
env_file="$root/.env"
state_root="$root/home-state"
backup_parent=/home/deploy/oc-cockpit-backups
timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
backup="$backup_parent/home-enable-$timestamp"
key_temp=""

test "$(id -un)" = deploy
test -f "$env_file" && test ! -L "$env_file"
test "$(stat -c %U:%G "$env_file")" = deploy:deploy
test "$(stat -c %a "$env_file")" = 600
test -d "$state_root" && test ! -L "$state_root"
test "$(stat -c %U:%G "$state_root")" = deploy:deploy
test "$(stat -c %a "$state_root")" = 700
current_enabled="$(
  docker inspect oc-panel --format '{{range .Config.Env}}{{println .}}{{end}}' |
    sed -n 's/^OC_HOME_ENABLED=//p'
)"
test "$current_enabled" = 0 || {
  echo 'official Home is not in the expected disabled state' >&2
  exit 2
}

install -d -m 0700 "$backup_parent" "$backup"
cp -a "$env_file" "$backup/env.before"
cp -a "$root/docker-compose.yml" "$backup/docker-compose.yml"
cp -a "$root/docker-compose.override.yml" "$backup/docker-compose.override.yml"
tar --numeric-owner -cpf "$backup/home-state.before.tar" -C "$state_root" .
sha256sum "$backup/env.before" "$backup/home-state.before.tar" > "$backup/SHA256SUMS"

rollback() {
  local status=$?
  local failed_line="${1:-unknown}"
  trap - ERR
  set +e
  if [[ -n "$key_temp" ]]; then rm -f -- "$key_temp"; fi
  docker inspect oc-panel > "$backup/panel.failed.inspect.json" 2>/dev/null
  docker logs oc-panel > "$backup/panel.failed.log" 2>&1
  cp -a "$backup/env.before" "$env_file"
  find "$state_root" -mindepth 1 -maxdepth 1 -exec rm -rf -- {} +
  tar -xpf "$backup/home-state.before.tar" -C "$state_root"
  cd "$root"
  docker compose up -d --no-deps --force-recreate panel >/dev/null
  for _ in $(seq 1 60); do
    if [[ "$(docker inspect oc-panel --format '{{.State.Status}}/{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' 2>/dev/null)" == running/healthy ]]; then
      break
    fi
    sleep 1
  done
  printf 'Official Home enablement rolled back at remote line %s; backup=%s\n' \
    "$failed_line" "$backup" >&2
  exit "$status"
}
trap 'rollback "$LINENO"' ERR

claim_secret="$(openssl rand -base64 32 | tr -d '\n')"
key_temp="$(mktemp "$root/.home-handoff-key.XXXXXX")"
chmod 0600 "$key_temp"
openssl genpkey -algorithm ED25519 -out "$key_temp" 2>/dev/null
handoff_key="$(base64 -w0 "$key_temp")"
export CONTEXTOCTOPUS_HOME_CLAIM_SECRET="$claim_secret"
export CONTEXTOCTOPUS_HOME_HANDOFF_KEY="$handoff_key"

python3 - "$env_file" <<'PY'
import os
import stat
import sys
from pathlib import Path

path = Path(sys.argv[1])
updates = {
    "OC_PANEL_RUNTIME_UID": str(os.getuid()),
    "OC_PANEL_RUNTIME_GID": str(os.getgid()),
    "OC_HOME_ENABLED": "1",
    "OC_HOME_PUBLIC_ORIGIN": "https://oc.enjoyapier.cloud",
    "OC_HOME_CLAIM_HASH_SECRET_B64": os.environ["CONTEXTOCTOPUS_HOME_CLAIM_SECRET"],
    "OC_HOME_HANDOFF_SIGNING_PRIVATE_KEY_B64": os.environ["CONTEXTOCTOPUS_HOME_HANDOFF_KEY"],
    "OC_BILLING_PROVIDER": "disabled",
}
required_empty = {
    "OC_HOME_INSTALLER_URL",
    "OC_HOME_INSTALLER_SHA256",
    "OC_HOME_PERSONAL_RELEASE_URL",
    "OC_HOME_PERSONAL_RELEASE_VERSION",
    "OC_HOME_MARKETPLACE_URL",
    "OC_HOME_ACTIVATION_SIGNING_PRIVATE_KEY_B64",
}
lines = path.read_text(encoding="utf-8").splitlines()
seen: dict[str, int] = {}
rendered: list[str] = []
for line in lines:
    key = line.split("=", 1)[0] if "=" in line and not line.startswith("#") else ""
    if key in updates or key in required_empty:
        seen[key] = seen.get(key, 0) + 1
        if seen[key] != 1:
            raise SystemExit(f"duplicate Home setting: {key}")
        if key in required_empty and line != f"{key}=":
            raise SystemExit(f"publication or activation setting must remain empty: {key}")
        rendered.append(f"{key}={updates[key]}" if key in updates else line)
    else:
        rendered.append(line)
for key in updates:
    if key not in seen:
        rendered.append(f"{key}={updates[key]}")
for key in sorted(required_empty):
    if key not in seen:
        rendered.append(f"{key}=")
temporary = path.with_name(f".{path.name}.home-enable-{os.getpid()}")
descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
try:
    with os.fdopen(descriptor, "w", encoding="utf-8", closefd=False) as output:
        output.write("\n".join(rendered) + "\n")
        output.flush()
    os.fsync(descriptor)
finally:
    os.close(descriptor)
os.replace(temporary, path)
os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
parent = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
try:
    os.fsync(parent)
finally:
    os.close(parent)
PY

unset CONTEXTOCTOPUS_HOME_CLAIM_SECRET CONTEXTOCTOPUS_HOME_HANDOFF_KEY claim_secret handoff_key
rm -f -- "$key_temp"
key_temp=""

cd "$root"
docker compose config >/dev/null
docker compose up -d --no-deps --force-recreate panel >/dev/null
for _ in $(seq 1 60); do
  state="$(docker inspect oc-panel --format '{{.State.Status}}/{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' 2>/dev/null || true)"
  [[ "$state" == running/healthy ]] && break
  sleep 1
done
test "${state:-}" = running/healthy
test "$(docker inspect oc-panel --format '{{.Config.User}}')" = "$(id -u):$(id -g)"
test "$(stat -c %a "$state_root")" = 700
test -f "$state_root/home-state.json" && test ! -L "$state_root/home-state.json"
test "$(stat -c %a "$state_root/home-state.json")" = 600
test "$(stat -c %U:%G "$state_root/home-state.json")" = deploy:deploy

health_status="$(curl --silent --show-error --output /dev/null --write-out '%{http_code}' --max-time 20 https://oc.enjoyapier.cloud/api/health)"
test "$health_status" = 200
home_body="$backup/home-anonymous.json"
home_status="$(curl --silent --show-error --output "$home_body" --write-out '%{http_code}' --max-time 20 https://oc.enjoyapier.cloud/api/home)"
test "$home_status" = 401
grep -Fq 'official_session_required' "$home_body"
catalog_status="$(curl --silent --show-error --output "$backup/catalog.json" --write-out '%{http_code}' --max-time 20 https://oc.enjoyapier.cloud/api/home/catalog)"
test "$catalog_status" = 200
grep -Fq 'contextoctopus.catalog/1' "$backup/catalog.json"
install_status="$(curl --silent --show-error --output /dev/null --write-out '%{http_code}' --max-time 20 https://oc.enjoyapier.cloud/api/home/install-options)"
test "$install_status" = 401
auth_headers="$backup/auth-start.headers"
auth_status="$(curl --silent --show-error --output /dev/null --dump-header "$auth_headers" --write-out '%{http_code}' --max-time 20 'https://oc.enjoyapier.cloud/api/auth/start?return_to=%2Fconsole')"
test "$auth_status" = 302
grep -Eiq '^location: https://api\.workos\.com/' "$auth_headers"

python3 - "$backup/receipt.json" "$backup" "$state_root/home-state.json" <<'PY'
import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

receipt = Path(sys.argv[1])
backup = Path(sys.argv[2])
state = Path(sys.argv[3])
document = {
    "schema": "contextoctopus.official-home-production-enablement/1",
    "enabled_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
    "official_origin": "https://oc.enjoyapier.cloud",
    "billing_provider": "disabled",
    "installer_publication": False,
    "bootstrap_instance": False,
    "backup": str(backup),
    "initial_state_sha256": hashlib.sha256(state.read_bytes()).hexdigest(),
    "checks": [
        "panel-healthy",
        "anonymous-home-401",
        "catalog-200",
        "install-options-401",
        "workos-start-302",
    ],
}
receipt.write_text(json.dumps(document, sort_keys=True, indent=2) + "\n", encoding="utf-8")
receipt.chmod(0o600)
PY

trap - ERR
printf '%s\n' "$backup/receipt.json"
REMOTE_SCRIPT
)"

[[ "$remote_receipt" == /home/deploy/oc-cockpit-backups/home-enable-*/receipt.json ]] || \
  die "unexpected remote receipt: $remote_receipt"

home_status="$(curl --silent --show-error --output /tmp/contextoctopus-home-anonymous.json \
  --write-out '%{http_code}' --max-time 20 https://oc.enjoyapier.cloud/api/home)"
[[ "$home_status" == 401 ]] || die "anonymous Home returned HTTP $home_status"
grep -Fq 'official_session_required' /tmp/contextoctopus-home-anonymous.json || \
  die 'anonymous Home did not request the official session'
rm -f /tmp/contextoctopus-home-anonymous.json

printf 'Official Home enabled; receipt=%s\n' "$remote_receipt"

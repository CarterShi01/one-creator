#!/usr/bin/env bash
# Enable the explicit no-charge preview billing adapter on official Home.
set -Eeuo pipefail
umask 077

die() {
  printf 'ContextOctopus preview billing enablement: %s\n' "$*" >&2
  exit 1
}

[[ "${CONTEXTOCTOPUS_ENABLE_PREVIEW_BILLING:-}" == YES ]] || \
  die 'set CONTEXTOCTOPUS_ENABLE_PREVIEW_BILLING=YES for this production mutation'

deploy_host="${CONTEXTOCTOPUS_DEPLOY_HOST:-beijing-idea-factory}"
command -v ssh >/dev/null 2>&1 || die 'ssh is required'
command -v curl >/dev/null 2>&1 || die 'curl is required'

remote_receipt="$(ssh "$deploy_host" bash -s <<'REMOTE_SCRIPT'
set -Eeuo pipefail
umask 077

root=/home/deploy/oc-cockpit
env_file="$root/.env"
state_root="$root/home-state"
state_file="$state_root/home-state.json"
backup_parent=/home/deploy/oc-cockpit-backups
timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
backup="$backup_parent/preview-billing-$timestamp"
key_temp=""

test "$(id -un)" = deploy
test "$root" = /home/deploy/oc-cockpit
test "$state_root" = /home/deploy/oc-cockpit/home-state
test -f "$env_file" && test ! -L "$env_file"
test "$(stat -c %U:%G "$env_file")" = deploy:deploy
test "$(stat -c %a "$env_file")" = 600
test -d "$state_root" && test ! -L "$state_root"
test "$(stat -c %U:%G "$state_root")" = deploy:deploy
test "$(stat -c %a "$state_root")" = 700
test -f "$state_file" && test ! -L "$state_file"
test "$(stat -c %U:%G "$state_file")" = deploy:deploy
test "$(stat -c %a "$state_file")" = 600

container_env="$(docker inspect oc-panel --format '{{range .Config.Env}}{{println .}}{{end}}')"
test "$(sed -n 's/^OC_HOME_ENABLED=//p' <<<"$container_env")" = 1
test "$(sed -n 's/^OC_BILLING_PROVIDER=//p' <<<"$container_env")" = disabled
test -z "$(sed -n 's/^OC_HOME_ACTIVATION_SIGNING_PRIVATE_KEY_B64=//p' <<<"$container_env")"
test -z "$(sed -n 's/^OC_HOME_ACTIVATION_ISSUER=//p' <<<"$container_env")"

for key in OC_BILLING_PROVIDER OC_HOME_ACTIVATION_SIGNING_PRIVATE_KEY_B64 \
  OC_HOME_PUBLIC_ORIGIN; do
  test "$(grep -Ec "^${key}=" "$env_file")" = 1
done
issuer_count="$(grep -Ec '^OC_HOME_ACTIVATION_ISSUER=' "$env_file" || true)"
test "$issuer_count" = 0 || test "$issuer_count" = 1
test "$(sed -n 's/^OC_BILLING_PROVIDER=//p' "$env_file")" = disabled
test -z "$(sed -n 's/^OC_HOME_ACTIVATION_SIGNING_PRIVATE_KEY_B64=//p' "$env_file")"
test -z "$(sed -n 's/^OC_HOME_ACTIVATION_ISSUER=//p' "$env_file")"
official_origin="$(sed -n 's/^OC_HOME_PUBLIC_ORIGIN=//p' "$env_file")"
[[ "$official_origin" =~ ^https://[^/]+$ ]]

install -d -m 0700 "$backup_parent" "$backup"
cp -a "$env_file" "$backup/env.before"
tar --numeric-owner -cpf "$backup/home-state.before.tar" -C "$state_root" .
sha256sum "$backup/env.before" "$backup/home-state.before.tar" > "$backup/SHA256SUMS"
state_before="$(sha256sum "$state_file" | cut -d' ' -f1)"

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
  printf 'Preview billing enablement rolled back at remote line %s; backup=%s\n' \
    "$failed_line" "$backup" >&2
  exit "$status"
}
trap 'rollback "$LINENO"' ERR

key_temp="$(mktemp "$root/.home-activation-key.XXXXXX")"
chmod 0600 "$key_temp"
openssl genpkey -algorithm ED25519 -out "$key_temp" 2>/dev/null
public_key_digest="$(openssl pkey -in "$key_temp" -pubout -outform DER 2>/dev/null | sha256sum | cut -d' ' -f1)"
key_id="${public_key_digest:0:24}"

python3 - "$env_file" "$key_temp" "$official_origin" <<'PY'
import base64
import os
import stat
import sys
from pathlib import Path

path = Path(sys.argv[1])
key_path = Path(sys.argv[2])
issuer = sys.argv[3]
updates = {
    "OC_BILLING_PROVIDER": "preview",
    "OC_HOME_ACTIVATION_SIGNING_PRIVATE_KEY_B64": base64.b64encode(key_path.read_bytes()).decode("ascii"),
    "OC_HOME_ACTIVATION_ISSUER": issuer,
}
lines = path.read_text(encoding="utf-8").splitlines()
seen: set[str] = set()
rendered: list[str] = []
for line in lines:
    key = line.split("=", 1)[0] if "=" in line and not line.startswith("#") else ""
    if key not in updates:
        rendered.append(line)
        continue
    if key in seen:
        raise SystemExit(f"duplicate preview billing setting: {key}")
    seen.add(key)
    rendered.append(f"{key}={updates[key]}")
required_existing = {
    "OC_BILLING_PROVIDER",
    "OC_HOME_ACTIVATION_SIGNING_PRIVATE_KEY_B64",
}
if not required_existing.issubset(seen):
    raise SystemExit("preview billing settings are incomplete")
if "OC_HOME_ACTIVATION_ISSUER" not in seen:
    rendered.append(f"OC_HOME_ACTIVATION_ISSUER={updates['OC_HOME_ACTIVATION_ISSUER']}")
temporary = path.with_name(f".{path.name}.preview-billing-{os.getpid()}")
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
rm -f -- "$key_temp"
key_temp=""

cd "$root"
docker compose config >/dev/null
docker compose up -d --no-deps --force-recreate panel >/dev/null
state=""
for _ in $(seq 1 60); do
  state="$(docker inspect oc-panel --format '{{.State.Status}}/{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' 2>/dev/null || true)"
  [[ "$state" == running/healthy ]] && break
  sleep 1
done
test "$state" = running/healthy
test "$(sha256sum "$state_file" | cut -d' ' -f1)" = "$state_before"

container_env="$(docker inspect oc-panel --format '{{range .Config.Env}}{{println .}}{{end}}')"
test "$(sed -n 's/^OC_BILLING_PROVIDER=//p' <<<"$container_env")" = preview
test "$(sed -n 's/^OC_HOME_ACTIVATION_ISSUER=//p' <<<"$container_env")" = "$official_origin"
test -n "$(sed -n 's/^OC_HOME_ACTIVATION_SIGNING_PRIVATE_KEY_B64=//p' <<<"$container_env")"
runtime_key_id="$(docker exec oc-panel node --input-type=module -e '
import { ActivationSigner } from "./dist/panel/src/home/activation.js";
const signer = new ActivationSigner(
  process.env.OC_HOME_ACTIVATION_SIGNING_PRIVATE_KEY_B64,
  process.env.OC_HOME_ACTIVATION_ISSUER,
);
console.log(signer.keyId);
')"
test "$runtime_key_id" = "$key_id"

test "$(curl --silent --show-error --output /dev/null --write-out '%{http_code}' --max-time 20 https://oc.enjoyapier.cloud/api/health)" = 200
home_body="$backup/home-anonymous.json"
test "$(curl --silent --show-error --output "$home_body" --write-out '%{http_code}' --max-time 20 https://oc.enjoyapier.cloud/api/home)" = 401
grep -Fq official_session_required "$home_body"
test "$(curl --silent --show-error --output "$backup/catalog.json" --write-out '%{http_code}' --max-time 20 https://oc.enjoyapier.cloud/api/home/catalog)" = 200
grep -Fq contextoctopus.catalog/1 "$backup/catalog.json"

python3 - "$backup/receipt.json" "$backup" "$state_before" "$key_id" "$official_origin" <<'PY'
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

receipt, backup, state_sha, key_id, issuer = sys.argv[1:]
document = {
    "schema": "contextoctopus.preview-billing-enablement/1",
    "enabled_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
    "billing_provider": "preview",
    "charged": False,
    "issuer": issuer,
    "activation_key_id": key_id,
    "home_state_sha256": state_sha,
    "backup": backup,
    "checks": [
        "panel-healthy",
        "public-health-200",
        "anonymous-home-401",
        "catalog-200",
        "home-state-unchanged",
        "runtime-key-id-matched",
    ],
}
path = Path(receipt)
path.write_text(json.dumps(document, sort_keys=True, indent=2) + "\n", encoding="utf-8")
path.chmod(0o600)
PY

trap - ERR
printf '%s\n' "$backup/receipt.json"
REMOTE_SCRIPT
)"

[[ "$remote_receipt" == /home/deploy/oc-cockpit-backups/preview-billing-*/receipt.json ]] || \
  die "unexpected remote receipt: $remote_receipt"

test "$(curl --silent --show-error --output /dev/null --write-out '%{http_code}' --max-time 20 https://oc.enjoyapier.cloud/api/health)" = 200 || \
  die 'public health verification failed after preview billing enablement'

printf 'ContextOctopus preview billing enabled with no charge. Receipt: %s:%s\n' \
  "$deploy_host" "$remote_receipt"

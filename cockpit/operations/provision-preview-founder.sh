#!/usr/bin/env bash
# Link the existing preview Cockpit to one founder Account at Enterprise access.
set -Eeuo pipefail
umask 077

die() {
  printf 'ContextOctopus preview founder provisioning: %s\n' "$*" >&2
  exit 1
}

[[ "${CONTEXTOCTOPUS_PROVISION_PREVIEW_FOUNDER:-}" == YES ]] || \
  die 'set CONTEXTOCTOPUS_PROVISION_PREVIEW_FOUNDER=YES for this production mutation'

founder_email="${CONTEXTOCTOPUS_FOUNDER_EMAIL:-}"
[[ "$founder_email" =~ ^[^[:space:]@]+@[^[:space:]@]+\.[^[:space:]@]+$ ]] || \
  die 'set CONTEXTOCTOPUS_FOUNDER_EMAIL to the existing official Account email'

deploy_host="${CONTEXTOCTOPUS_DEPLOY_HOST:-beijing-idea-factory}"
instance_id="${CONTEXTOCTOPUS_FOUNDER_COCKPIT_ID:-founder-cockpit}"
instance_name="${CONTEXTOCTOPUS_FOUNDER_COCKPIT_NAME:-Founder Cockpit}"
version="${CONTEXTOCTOPUS_FOUNDER_COCKPIT_VERSION:-preview}"

[[ "$instance_id" =~ ^[A-Za-z0-9][A-Za-z0-9._~-]{2,95}$ ]] || die 'invalid Cockpit ID'
[[ -n "$instance_name" && ${#instance_name} -le 80 ]] || die 'invalid Cockpit name'
[[ -n "$version" && ${#version} -le 64 ]] || die 'invalid Cockpit version'

founder_email_b64="$(printf '%s' "$founder_email" | base64 -w0)"
instance_name_b64="$(printf '%s' "$instance_name" | base64 -w0)"
version_b64="$(printf '%s' "$version" | base64 -w0)"

remote_receipt="$(ssh "$deploy_host" \
  "FOUNDER_EMAIL_B64='$founder_email_b64' INSTANCE_ID='$instance_id' INSTANCE_NAME_B64='$instance_name_b64' INSTANCE_VERSION_B64='$version_b64' bash -s" <<'REMOTE_SCRIPT'
set -Eeuo pipefail
umask 077

FOUNDER_EMAIL="$(printf '%s' "$FOUNDER_EMAIL_B64" | base64 -d)"
INSTANCE_NAME="$(printf '%s' "$INSTANCE_NAME_B64" | base64 -d)"
INSTANCE_VERSION="$(printf '%s' "$INSTANCE_VERSION_B64" | base64 -d)"
unset FOUNDER_EMAIL_B64 INSTANCE_NAME_B64 INSTANCE_VERSION_B64

root=/home/deploy/oc-cockpit
state_root="$root/home-state"
state_file="$state_root/home-state.json"
backup_parent=/home/deploy/oc-cockpit-backups
timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
backup="$backup_parent/founder-provision-$timestamp"

test "$(id -un)" = deploy
test -d "$state_root" && test ! -L "$state_root"
test -f "$state_file" && test ! -L "$state_file"
test "$(stat -c %U:%G "$state_file")" = deploy:deploy
test "$(stat -c %a "$state_file")" = 600
install -d -m 0700 "$backup_parent" "$backup"
cp -a "$state_file" "$backup/home-state.before.json"
sha256sum "$backup/home-state.before.json" > "$backup/SHA256SUMS"

rollback() {
  local status=$?
  trap - ERR
  set +e
  cp -a "$backup/home-state.before.json" "$state_file"
  printf 'Preview founder provisioning rolled back; backup=%s\n' "$backup" >&2
  exit "$status"
}
trap rollback ERR

docker exec -i \
  -e FOUNDER_EMAIL="$FOUNDER_EMAIL" \
  -e INSTANCE_ID="$INSTANCE_ID" \
  -e INSTANCE_NAME="$INSTANCE_NAME" \
  -e INSTANCE_VERSION="$INSTANCE_VERSION" \
  oc-panel node --input-type=module <<'NODE'
import { FileHomeRepository } from "./dist/panel/src/home/file-store.js";

const repository = new FileHomeRepository(process.env.OC_HOME_STATE_DIR);
const now = new Date().toISOString();
repository.update((state) => {
  const account = state.accounts.find((candidate) => (
    candidate.email.toLowerCase() === process.env.FOUNDER_EMAIL.toLowerCase()
  ));
  if (!account) throw new Error("founder official Account not found");
  const linked = {
    id: process.env.INSTANCE_ID,
    ownerAccountId: account.id,
    name: process.env.INSTANCE_NAME,
    placement: "existing_server",
    status: "ready",
    statusReason: "healthy",
    cockpitPath: "/cockpit",
    version: process.env.INSTANCE_VERSION,
    lastSeenAt: now,
    planId: "enterprise",
    activationStatus: "free",
    publicKeyPem: null,
    publicKeyThumbprint: null,
    enabledComponents: ["core", "projects", "work", "expert_teams"],
    componentsRevision: 1,
    activationRequestDigests: [],
    primary: true,
    createdAt: now,
    updatedAt: now,
  };
  const existing = state.instances.find((candidate) => candidate.id === linked.id);
  if (existing && existing.ownerAccountId !== account.id) {
    throw new Error("Cockpit is already linked to a different Account");
  }
  state.instances = [
    ...state.instances
      .filter((candidate) => candidate.id !== linked.id)
      .map((candidate) => candidate.ownerAccountId === account.id
        ? { ...candidate, primary: false, updatedAt: now }
        : candidate),
    existing ? { ...linked, createdAt: existing.createdAt, componentsRevision: existing.componentsRevision + 1 } : linked,
  ];
});
const result = repository.read();
const account = result.accounts.find((candidate) => candidate.email.toLowerCase() === process.env.FOUNDER_EMAIL.toLowerCase());
const instance = result.instances.find((candidate) => candidate.id === process.env.INSTANCE_ID);
if (!account || instance?.ownerAccountId !== account.id || instance.planId !== "enterprise"
    || instance.status !== "ready" || !instance.primary) {
  throw new Error("founder Cockpit verification failed");
}
NODE

test "$(stat -c %a "$state_file")" = 600
test "$(stat -c %U:%G "$state_file")" = deploy:deploy
test "$(curl --silent --show-error --output /dev/null --write-out '%{http_code}' --max-time 20 https://oc.enjoyapier.cloud/api/health)" = 200

python3 - "$backup/receipt.json" "$backup" "$state_file" "$FOUNDER_EMAIL" "$INSTANCE_ID" <<'PY'
import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

receipt, backup, state_file, email, instance_id = sys.argv[1:]
state_sha = hashlib.sha256(Path(state_file).read_bytes()).hexdigest()
document = {
    "schema": "contextoctopus.preview-founder-provisioning/1",
    "provisioned_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
    "account_email": email,
    "cockpit_id": instance_id,
    "plan": "enterprise",
    "charged": False,
    "state_sha256": state_sha,
    "backup": backup,
    "checks": ["account-existed", "cockpit-linked", "enterprise-plan", "primary-ready", "public-health-200"],
}
path = Path(receipt)
path.write_text(json.dumps(document, sort_keys=True, indent=2) + "\n", encoding="utf-8")
path.chmod(0o600)
PY

trap - ERR
printf '%s\n' "$backup/receipt.json"
REMOTE_SCRIPT
)"

[[ "$remote_receipt" == /home/deploy/oc-cockpit-backups/founder-provision-*/receipt.json ]] || \
  die "unexpected remote receipt: $remote_receipt"

printf 'ContextOctopus preview founder linked at Enterprise access. Receipt: %s:%s\n' \
  "$deploy_host" "$remote_receipt"

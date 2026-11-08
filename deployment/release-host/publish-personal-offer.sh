#!/usr/bin/env bash
# Publish one already-verified immutable Personal release into official Home.
set -Eeuo pipefail
umask 077

die() {
  printf 'ContextOctopus Personal offer publication: %s\n' "$*" >&2
  exit 1
}

[[ "${CONTEXTOCTOPUS_PUBLISH_PERSONAL_OFFER:-}" == YES ]] || \
  die 'set CONTEXTOCTOPUS_PUBLISH_PERSONAL_OFFER=YES for this production mutation'
[[ "$#" == 2 ]] || die 'usage: publish-personal-offer.sh RECEIPT PUBLICATION_PACKAGE'

receipt="$1"
package="$2"
deploy_host="${CONTEXTOCTOPUS_DEPLOY_HOST:-beijing-idea-factory}"
expected_version="${CONTEXTOCTOPUS_EXPECT_CURRENT_PERSONAL_VERSION:-}"
repository_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

[[ -f "$receipt" && ! -L "$receipt" ]] || die 'receipt must be a regular file'
[[ -f "$package" && ! -L "$package" ]] || die 'publication package must be a regular file'
command -v ssh >/dev/null 2>&1 || die 'ssh is required'
command -v python3 >/dev/null 2>&1 || die 'python3 is required'

# The verifier downloads every public byte without redirects and compares it
# with the exact retained CI package before Home can advertise the release.
verification="$({
  python3 "$repository_root/deployment/release_host.py" verify-publication \
    --receipt "$receipt" \
    --package "$package" \
    --public-base-url https://oc.enjoyapier.cloud/releases
})" || die 'public release verification failed'

# Home must never advertise a release whose launcher can be downloaded but
# whose digest-pinned runtime is still private. This probe intentionally uses
# only registry-issued anonymous pull tokens; no ambient Docker credentials or
# GitHub token can make a private package look public.
image_verification="$({
  python3 "$repository_root/deployment/public_oci.py" \
    --publication-package "$package"
})" || die 'publication OCI images are not anonymously pullable'
image_count="$(python3 -c '
import json, sys
document = json.load(sys.stdin)
if (
    document.get("schema") != "contextoctopus.public-oci-verification/1"
    or document.get("ok") is not True
    or document.get("access") != "anonymous-exact-digest"
    # Releases with the Panel in OC App publish the installer and six runtime
    # images; earlier releases also published a separate Panel image.
    or document.get("image_count") not in (7, 8)
    or len(document.get("images", [])) != document.get("image_count")
):
    raise SystemExit("anonymous OCI verification result is invalid")
print(document["image_count"])
' <<<"$image_verification")" || die 'anonymous OCI verification result is invalid'
[[ "$image_count" == 7 || "$image_count" == 8 ]] || die 'Personal publication must expose the installer and its runtime OCI images'

mapfile -t offer < <(python3 -c '
import json, sys
document = json.load(sys.stdin)
if document.get("schema") != "contextoctopus.personal-release-public-verification/1" or not document.get("ok"):
    raise SystemExit("public verification result is invalid")
version = document["version"]
artifacts = {row["filename"]: row for row in document["artifacts"]}
installer_name = f"contextoctopus-installer-{version}"
release_name = f"contextoctopus-personal-{version}.tar.gz"
for name in (installer_name, release_name):
    if name not in artifacts:
        raise SystemExit(f"verified artifact is absent: {name}")
print(version)
print(artifacts[installer_name]["url"])
print(artifacts[installer_name]["sha256"])
print(artifacts[release_name]["url"])
' <<<"$verification")
[[ "${#offer[@]}" == 4 ]] || die 'public verification did not yield one closed offer'

remote_receipt="$(ssh "$deploy_host" bash -s -- \
  "${offer[0]}" "${offer[1]}" "${offer[2]}" "${offer[3]}" "$expected_version" "$image_count" <<'REMOTE_SCRIPT'
set -Eeuo pipefail
umask 077

version="$1"
installer_url="$2"
installer_sha="$3"
release_url="$4"
expected_version="$5"
image_count="$6"
root=/home/deploy/oc-cockpit
env_file="$root/.env"
state_file="$root/home-state/home-state.json"
backup_parent=/home/deploy/oc-cockpit-backups
timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
backup="$backup_parent/personal-offer-$version-$timestamp"

[[ "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+(-[0-9A-Za-z.-]+)?$ ]]
[[ "$installer_sha" =~ ^[0-9a-f]{64}$ ]]
base="https://oc.enjoyapier.cloud/releases/personal/$version"
test "$installer_url" = "$base/contextoctopus-installer-$version"
test "$release_url" = "$base/contextoctopus-personal-$version.tar.gz"
test "$(id -un)" = deploy
test -f "$env_file" && test ! -L "$env_file"
test "$(stat -c %U:%G "$env_file")" = deploy:deploy
test "$(stat -c %a "$env_file")" = 600
test -f "$state_file" && test ! -L "$state_file"
test "$(stat -c %U:%G "$state_file")" = deploy:deploy
test "$(stat -c %a "$state_file")" = 600
effective_home="$(
  docker inspect oc-panel --format '{{range .Config.Env}}{{println .}}{{end}}' |
    sed -n 's/^OC_HOME_ENABLED=//p'
)"
test "$effective_home" = 1
test "$image_count" = 7 || test "$image_count" = 8

for key in OC_HOME_INSTALLER_URL OC_HOME_INSTALLER_SHA256 \
  OC_HOME_PERSONAL_RELEASE_URL OC_HOME_PERSONAL_RELEASE_VERSION OC_HOME_MARKETPLACE_URL; do
  test "$(grep -Ec "^${key}=" "$env_file")" = 1
done
current_version="$(sed -n 's/^OC_HOME_PERSONAL_RELEASE_VERSION=//p' "$env_file")"
test "$current_version" = "$expected_version" || {
  printf 'expected current release %q but found %q\n' "$expected_version" "$current_version" >&2
  exit 2
}

install -d -m 0700 "$backup_parent" "$backup"
cp -a "$env_file" "$backup/env.before"
state_before="$(sha256sum "$state_file" | cut -d' ' -f1)"

rollback() {
  local status=$?
  local failed_line="${1:-unknown}"
  trap - ERR
  set +e
  docker inspect oc-panel > "$backup/panel.failed.inspect.json" 2>/dev/null
  docker logs oc-panel > "$backup/panel.failed.log" 2>&1
  cp -a "$backup/env.before" "$env_file"
  cd "$root"
  docker compose up -d --no-deps --force-recreate panel >/dev/null
  printf 'Personal offer publication rolled back at remote line %s; backup=%s\n' \
    "$failed_line" "$backup" >&2
  exit "$status"
}
trap 'rollback "$LINENO"' ERR

export CONTEXTOCTOPUS_OFFER_VERSION="$version"
export CONTEXTOCTOPUS_OFFER_INSTALLER_URL="$installer_url"
export CONTEXTOCTOPUS_OFFER_INSTALLER_SHA="$installer_sha"
export CONTEXTOCTOPUS_OFFER_RELEASE_URL="$release_url"
python3 - "$env_file" <<'PY'
import os
import stat
import sys
from pathlib import Path

path = Path(sys.argv[1])
updates = {
    "OC_HOME_INSTALLER_URL": os.environ["CONTEXTOCTOPUS_OFFER_INSTALLER_URL"],
    "OC_HOME_INSTALLER_SHA256": os.environ["CONTEXTOCTOPUS_OFFER_INSTALLER_SHA"],
    "OC_HOME_PERSONAL_RELEASE_URL": os.environ["CONTEXTOCTOPUS_OFFER_RELEASE_URL"],
    "OC_HOME_PERSONAL_RELEASE_VERSION": os.environ["CONTEXTOCTOPUS_OFFER_VERSION"],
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
        raise SystemExit(f"duplicate Home offer setting: {key}")
    seen.add(key)
    rendered.append(f"{key}={updates[key]}")
if seen != set(updates):
    raise SystemExit("Home offer settings are incomplete")
temporary = path.with_name(f".{path.name}.personal-offer-{os.getpid()}")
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
unset CONTEXTOCTOPUS_OFFER_VERSION CONTEXTOCTOPUS_OFFER_INSTALLER_URL \
  CONTEXTOCTOPUS_OFFER_INSTALLER_SHA CONTEXTOCTOPUS_OFFER_RELEASE_URL

cd "$root"
docker compose config >/dev/null
docker compose up -d --no-deps --force-recreate panel >/dev/null
for _ in $(seq 1 60); do
  state="$(docker inspect oc-panel --format '{{.State.Status}}/{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' 2>/dev/null || true)"
  [[ "$state" == running/healthy ]] && break
  sleep 1
done
test "${state:-}" = running/healthy
test "$(sha256sum "$state_file" | cut -d' ' -f1)" = "$state_before"
test "$(curl --silent --show-error --output /dev/null --write-out '%{http_code}' --max-time 20 https://oc.enjoyapier.cloud/api/health)" = 200
home_body="$backup/home-anonymous.json"
test "$(curl --silent --show-error --output "$home_body" --write-out '%{http_code}' --max-time 20 https://oc.enjoyapier.cloud/api/home)" = 401
grep -Fq 'official_session_required' "$home_body"

python3 - "$backup/receipt.json" "$backup" "$version" "$installer_url" "$installer_sha" "$release_url" "$image_count" <<'PY'
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

receipt, backup, version, installer_url, installer_sha, release_url, image_count = sys.argv[1:]
document = {
    "schema": "contextoctopus.official-home-personal-offer/1",
    "published_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
    "version": version,
    "installer_url": installer_url,
    "installer_sha256": installer_sha,
    "release_url": release_url,
    "marketplace_available": False,
    "anonymous_image_access": True,
    "public_image_count": int(image_count),
    "billing_provider": "disabled",
    "backup": backup,
}
path = Path(receipt)
path.write_text(json.dumps(document, sort_keys=True, indent=2) + "\n", encoding="utf-8")
path.chmod(0o600)
PY

trap - ERR
printf '%s\n' "$backup/receipt.json"
REMOTE_SCRIPT
)"

[[ "$remote_receipt" == /home/deploy/oc-cockpit-backups/personal-offer-*/receipt.json ]] || \
  die "unexpected remote receipt: $remote_receipt"
printf 'Personal offer published; receipt=%s\n' "$remote_receipt"

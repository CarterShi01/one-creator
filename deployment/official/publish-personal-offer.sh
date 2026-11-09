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
[[ "$#" == 3 ]] || \
  die 'usage: publish-personal-offer.sh RECEIPT PUBLICATION_PACKAGE OFFICIAL_IDENTITY_IMAGE'

receipt="$1"
package="$2"
home_image="$3"
deploy_host="${CONTEXTOCTOPUS_DEPLOY_HOST:-beijing-idea-factory}"
expected_version="${CONTEXTOCTOPUS_EXPECT_CURRENT_PERSONAL_VERSION:-}"
repository_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

[[ "$expected_version" =~ ^[0-9]+\.[0-9]+\.[0-9]+(-[0-9A-Za-z.-]+)?$ ]] || \
  die 'CONTEXTOCTOPUS_EXPECT_CURRENT_PERSONAL_VERSION must name the current release'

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
    or document.get("image_count") != 7
    or len(document.get("images", [])) != 7
):
    raise SystemExit("anonymous OCI verification result is invalid")
print(document["image_count"])
' <<<"$image_verification")" || die 'anonymous OCI verification result is invalid'
[[ "$image_count" == 7 ]] || die 'Personal publication must expose the installer and six runtime OCI images'
home_verification="$({
  python3 "$repository_root/deployment/public_oci.py" \
    --image-name official-identity \
    --image-reference "$home_image"
})" || die 'official identity image is not anonymously pullable'
python3 -c '
import json, sys
document = json.load(sys.stdin)
expected = sys.argv[1]
rows = document.get("images", [])
if (
    document.get("schema") != "contextoctopus.public-oci-verification/1"
    or document.get("ok") is not True
    or document.get("access") != "anonymous-exact-digest"
    or document.get("image_count") != 1
    or len(rows) != 1
):
    raise SystemExit("official identity verification result is invalid")
row = rows[0]
actual = "{}/{}@{}".format(row["registry"], row["repository"], row["digest"])
if row.get("name") != "official-identity" or actual != expected:
    raise SystemExit("official identity verification does not match the requested image")
' "$home_image" <<<"$home_verification" || die 'official identity image verification is invalid'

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
  "${offer[0]}" "${offer[1]}" "${offer[2]}" "${offer[3]}" "$expected_version" "$image_count" "$home_image" <<'REMOTE_SCRIPT'
set -Eeuo pipefail
umask 077

version="$1"
installer_url="$2"
installer_sha="$3"
release_url="$4"
expected_version="$5"
image_count="$6"
home_image="$7"
root=/home/deploy/contextoctopus-official-home
compose_file="$root/compose.yaml"
env_file=/home/deploy/oc-cockpit/.env
runtime_env="$root/runtime.env"
state_file=/home/deploy/oc-cockpit/home-state/home-state.json
container=contextoctopus-official-home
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
  docker inspect "$container" --format '{{range .Config.Env}}{{println .}}{{end}}' |
    sed -n 's/^OC_HOME_ENABLED=//p'
)"
test "$effective_home" = 1
test "$(docker inspect "$container" --format '{{index .Config.Labels "com.docker.compose.project"}}')" = contextoctopus-official-home
test "$(docker inspect "$container" --format '{{index .Config.Labels "com.docker.compose.service"}}')" = official-home
test "$image_count" = 7
[[ "$home_image" =~ ^oc\.enjoyapier\.cloud/contextoctopus/official/identity@sha256:[0-9a-f]{64}$ ]]

# The initial Official Home separation intentionally reused the existing
# secret-bearing Home env file and supplied four non-secret Compose inputs at
# the operator shell. Persist those exact observed inputs once so future offer
# publication and host reboot recovery never depend on that transient shell.
current_image="$(docker inspect "$container" --format '{{.Config.Image}}')"
current_user="$(docker inspect "$container" --format '{{.Config.User}}')"
current_state_root="$(
  docker inspect "$container" --format '{{range .Mounts}}{{if eq .Destination "/var/lib/contextoctopus-home"}}{{.Source}}{{end}}{{end}}'
)"
[[ "$current_image" =~ ^[^[:space:]]+@sha256:[0-9a-f]{64}$ ]]
[[ "$current_user" =~ ^[0-9]+:[0-9]+$ ]]
test "$current_state_root" = /home/deploy/oc-cockpit/home-state
export CONTEXTOCTOPUS_OFFICIAL_HOME_IMAGE="$current_image"
export CONTEXTOCTOPUS_OFFICIAL_HOME_USER="$current_user"
export CONTEXTOCTOPUS_OFFICIAL_HOME_STATE_ROOT="$current_state_root"
python3 - "$runtime_env" <<'PY'
import os
import stat
import sys
from pathlib import Path

path = Path(sys.argv[1])
uid, gid = os.environ["CONTEXTOCTOPUS_OFFICIAL_HOME_USER"].split(":", 1)
rendered = (
    f"OC_OFFICIAL_HOME_IMAGE={os.environ['CONTEXTOCTOPUS_OFFICIAL_HOME_IMAGE']}\n"
    f"OC_OFFICIAL_HOME_RUNTIME_UID={uid}\n"
    f"OC_OFFICIAL_HOME_RUNTIME_GID={gid}\n"
    f"OC_OFFICIAL_HOME_STATE_ROOT={os.environ['CONTEXTOCTOPUS_OFFICIAL_HOME_STATE_ROOT']}\n"
)
if path.exists():
    if path.is_symlink() or not path.is_file() or path.read_text(encoding="utf-8") != rendered:
        raise SystemExit("Official Home runtime env does not match the live boundary")
    if stat.S_IMODE(path.stat().st_mode) != 0o600:
        raise SystemExit("Official Home runtime env mode is unsafe")
else:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        os.write(descriptor, rendered.encode())
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
PY
unset CONTEXTOCTOPUS_OFFICIAL_HOME_IMAGE CONTEXTOCTOPUS_OFFICIAL_HOME_USER \
  CONTEXTOCTOPUS_OFFICIAL_HOME_STATE_ROOT

for key in OC_HOME_INSTALLER_URL OC_HOME_INSTALLER_SHA256 \
  OC_HOME_PERSONAL_RELEASE_URL OC_HOME_PERSONAL_RELEASE_VERSION OC_HOME_MARKETPLACE_URL; do
  test "$(grep -Ec "^${key}=" "$env_file")" = 1
done
current_version="$(sed -n 's/^OC_HOME_PERSONAL_RELEASE_VERSION=//p' "$env_file")"
if [[ -z "$current_version" ]]; then
  # One-time migration from the initial plane-separation launch, where the
  # already-verified offer was supplied to Compose by the operator shell. Read
  # it only from the healthy Official Home container, validate every field,
  # then persist it before taking the rollback backup.
  live_env() {
    docker inspect "$container" --format '{{range .Config.Env}}{{println .}}{{end}}' |
      sed -n "s/^$1=//p"
  }
  live_version="$(live_env OC_HOME_PERSONAL_RELEASE_VERSION)"
  live_installer_url="$(live_env OC_HOME_INSTALLER_URL)"
  live_installer_sha="$(live_env OC_HOME_INSTALLER_SHA256)"
  live_release_url="$(live_env OC_HOME_PERSONAL_RELEASE_URL)"
  test "$live_version" = "$expected_version"
  live_base="https://oc.enjoyapier.cloud/releases/personal/$live_version"
  test "$live_installer_url" = "$live_base/contextoctopus-installer-$live_version"
  test "$live_release_url" = "$live_base/contextoctopus-personal-$live_version.tar.gz"
  [[ "$live_installer_sha" =~ ^[0-9a-f]{64}$ ]]
  export CONTEXTOCTOPUS_LIVE_VERSION="$live_version"
  export CONTEXTOCTOPUS_LIVE_INSTALLER_URL="$live_installer_url"
  export CONTEXTOCTOPUS_LIVE_INSTALLER_SHA="$live_installer_sha"
  export CONTEXTOCTOPUS_LIVE_RELEASE_URL="$live_release_url"
  python3 - "$env_file" <<'PY'
import os
import stat
import sys
from pathlib import Path

path = Path(sys.argv[1])
updates = {
    "OC_HOME_PERSONAL_RELEASE_VERSION": os.environ["CONTEXTOCTOPUS_LIVE_VERSION"],
    "OC_HOME_INSTALLER_URL": os.environ["CONTEXTOCTOPUS_LIVE_INSTALLER_URL"],
    "OC_HOME_INSTALLER_SHA256": os.environ["CONTEXTOCTOPUS_LIVE_INSTALLER_SHA"],
    "OC_HOME_PERSONAL_RELEASE_URL": os.environ["CONTEXTOCTOPUS_LIVE_RELEASE_URL"],
}
rendered = []
seen = set()
for line in path.read_text(encoding="utf-8").splitlines():
    key = line.split("=", 1)[0] if "=" in line and not line.startswith("#") else ""
    if key in updates:
        if key in seen:
            raise SystemExit("duplicate Home offer setting")
        seen.add(key)
        rendered.append(f"{key}={updates[key]}")
    else:
        rendered.append(line)
if seen != set(updates):
    raise SystemExit("Home offer settings are incomplete")
temporary = path.with_name(f".{path.name}.offer-migration-{os.getpid()}")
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
PY
  unset CONTEXTOCTOPUS_LIVE_VERSION CONTEXTOCTOPUS_LIVE_INSTALLER_URL \
    CONTEXTOCTOPUS_LIVE_INSTALLER_SHA CONTEXTOCTOPUS_LIVE_RELEASE_URL
  current_version="$live_version"
fi
test "$current_version" = "$expected_version" || {
  printf 'expected current release %q but found %q\n' "$expected_version" "$current_version" >&2
  exit 2
}

install -d -m 0700 "$backup_parent" "$backup"
cp -a "$env_file" "$backup/env.before"
cp -a "$runtime_env" "$backup/runtime.env.before"
state_backup_ready=0

rollback() {
  local status=$?
  local failed_line="${1:-unknown}"
  trap - ERR
  set +e
  docker inspect "$container" > "$backup/official-home.failed.inspect.json" 2>/dev/null
  docker logs "$container" > "$backup/official-home.failed.log" 2>&1
  cd "$root"
  docker compose --env-file "$env_file" --env-file "$runtime_env" \
    -f "$compose_file" stop --timeout 30 official-home >/dev/null 2>&1
  if [[ "$state_backup_ready" == 1 ]]; then
    cp -a "$backup/home-state.before.json" "$state_file"
  fi
  cp -a "$backup/env.before" "$env_file"
  cp -a "$backup/runtime.env.before" "$runtime_env"
  docker compose --env-file "$env_file" --env-file "$runtime_env" \
    -f "$compose_file" up -d --no-deps --force-recreate official-home >/dev/null
  printf 'Personal offer publication rolled back at remote line %s; backup=%s\n' \
    "$failed_line" "$backup" >&2
  exit "$status"
}
trap 'rollback "$LINENO"' ERR

# Stop the authority before copying its state. A newer identity service may migrate the
# Home schema as it starts; the source-stopped byte copy is what makes rollback
# to the previous image possible if that migration or a later smoke check
# fails. A successful migration is allowed to change the state digest.
cd "$root"
docker compose --env-file "$env_file" --env-file "$runtime_env" \
  -f "$compose_file" stop --timeout 30 official-home >/dev/null
cp -a "$state_file" "$backup/home-state.before.json"
state_backup_ready=1
state_before="$(sha256sum "$backup/home-state.before.json" | cut -d' ' -f1)"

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

export CONTEXTOCTOPUS_OFFICIAL_HOME_IMAGE="$home_image"
python3 - "$runtime_env" <<'PY'
import os
import stat
import sys
from pathlib import Path

path = Path(sys.argv[1])
lines = path.read_text(encoding="utf-8").splitlines()
rendered = []
seen = 0
for line in lines:
    if line.startswith("OC_OFFICIAL_HOME_IMAGE="):
        rendered.append(f"OC_OFFICIAL_HOME_IMAGE={os.environ['CONTEXTOCTOPUS_OFFICIAL_HOME_IMAGE']}")
        seen += 1
    else:
        rendered.append(line)
if seen != 1:
    raise SystemExit("Official Home runtime image setting is invalid")
temporary = path.with_name(f".{path.name}.offer-{os.getpid()}")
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
PY
unset CONTEXTOCTOPUS_OFFICIAL_HOME_IMAGE

cd "$root"
docker compose --env-file "$env_file" --env-file "$runtime_env" \
  -f "$compose_file" config >/dev/null
docker compose --env-file "$env_file" --env-file "$runtime_env" \
  -f "$compose_file" up -d --no-deps --force-recreate official-home >/dev/null
for _ in $(seq 1 60); do
  state="$(docker inspect "$container" --format '{{.State.Status}}/{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' 2>/dev/null || true)"
  [[ "$state" == running/healthy ]] && break
  sleep 1
done
test "${state:-}" = running/healthy
test "$(docker inspect "$container" --format '{{.Config.Image}}')" = "$home_image"
test -f "$state_file" && test ! -L "$state_file"
test "$(stat -c %U:%G "$state_file")" = deploy:deploy
test "$(stat -c %a "$state_file")" = 600
state_after="$(sha256sum "$state_file" | cut -d' ' -f1)"
test "$(curl --silent --show-error --output /dev/null --write-out '%{http_code}' --max-time 20 https://oc.enjoyapier.cloud/api/health)" = 200
home_body="$backup/home-anonymous.json"
test "$(curl --silent --show-error --output "$home_body" --write-out '%{http_code}' --max-time 20 https://oc.enjoyapier.cloud/api/home)" = 401
grep -Fq 'official_session_required' "$home_body"

python3 - "$backup/receipt.json" "$backup" "$version" "$installer_url" "$installer_sha" "$release_url" "$image_count" "$home_image" "$state_before" "$state_after" <<'PY'
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

receipt, backup, version, installer_url, installer_sha, release_url, image_count, home_image, state_before, state_after = sys.argv[1:]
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
    "official_home_image": home_image,
    "state_before_sha256": state_before,
    "state_after_sha256": state_after,
    "state_migrated": state_before != state_after,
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

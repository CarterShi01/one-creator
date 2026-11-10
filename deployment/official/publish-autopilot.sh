#!/usr/bin/env bash
# Atomically publish one already signed OC Autopilot directory to the official host.
set -Eeuo pipefail
umask 077

die() { printf 'OC Autopilot publication: %s\n' "$*" >&2; exit 1; }
[[ "${CONTEXTOCTOPUS_PUBLISH_AUTOPILOT:-}" == YES ]] || \
  die 'set CONTEXTOCTOPUS_PUBLISH_AUTOPILOT=YES for this production mutation'
[[ $# == 1 ]] || die 'usage: publish-autopilot.sh /absolute/signed/release-directory'

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
directory="$(realpath -- "$1")"
host="${CONTEXTOCTOPUS_DEPLOY_HOST:-beijing-idea-factory}"
python="${CONTEXTOCTOPUS_BUILD_PYTHON:-/usr/bin/python3.12}"
[[ "$directory" == /* && -d "$directory" && ! -L "$directory" ]] || die 'release directory is invalid'
"$python" "$root/deployment/official/autopilot_release.py" verify --directory "$directory" >/dev/null || \
  die 'local signed release verification failed'

readarray -t fields < <("$python" - "$directory/release.json" <<'PY'
import hashlib, json, sys
from pathlib import Path
path = Path(sys.argv[1]); value = json.loads(path.read_text())
print(value["version"]); print(value["source_revision"])
print(hashlib.sha256(path.read_bytes()).hexdigest()); print(value["archive"]["file"])
PY
)
version="${fields[0]}"; revision="${fields[1]}"; manifest_sha="${fields[2]}"; archive="${fields[3]}"
[[ "$version" =~ ^[0-9]+.[0-9]+.[0-9]+(-[0-9A-Za-z]+(.[0-9A-Za-z]+)*)?$ ]] || die 'unsafe version'
[[ "$revision" =~ ^[0-9a-f]{40}$ && "$manifest_sha" =~ ^[0-9a-f]{64}$ ]] || die 'unsafe release identity'

stage="$(ssh "$host" 'mktemp -d /home/deploy/oc-autopilot-publication.XXXXXX')"
case "$stage" in /home/deploy/oc-autopilot-publication.*) ;; *) die "unsafe remote stage: $stage" ;; esac
cleanup() {
  ssh "$host" "find '$stage' -mindepth 1 -delete && rmdir '$stage'" >/dev/null 2>&1 || true
}
trap cleanup EXIT
scp "$directory/install.sh" "$directory/release.json" "$directory/release.json.sig" \
  "$directory/$archive" "$host:$stage/"

ssh "$host" "STAGE='$stage' VERSION='$version' REVISION='$revision' MANIFEST_SHA='$manifest_sha' ARCHIVE='$archive' bash -s" <<'REMOTE'
set -Eeuo pipefail
[[ "$STAGE" == /home/deploy/oc-autopilot-publication.* && "$VERSION" =~ ^[0-9A-Za-z.-]+$ \
  && "$REVISION" =~ ^[0-9a-f]{40}$ && "$MANIFEST_SHA" =~ ^[0-9a-f]{64}$ \
  && "$ARCHIVE" =~ ^oc-autopilot-[0-9A-Za-z.-]+\.tar\.gz$ ]]
[[ "$(sha256sum "$STAGE/release.json" | cut -d' ' -f1)" == "$MANIFEST_SHA" ]]
python3 - "$STAGE" "$VERSION" "$REVISION" "$ARCHIVE" <<'PY'
import hashlib, json, os, sys
from pathlib import Path
root = Path(sys.argv[1])
version, revision, archive = sys.argv[2:]
value = json.loads((root / "release.json").read_text())
assert value["version"] == version and value["source_revision"] == revision
assert value["archive"]["file"] == archive
for key, name in (("installer", "install.sh"), ("archive", archive)):
    path = root / name
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    assert path.is_file() and not path.is_symlink()
    assert path.stat().st_size == value[key]["size"] and digest == value[key]["sha256"]
assert (root / "release.json.sig").stat().st_size == 64
PY

target="/var/www/contextoctopus-autopilot/releases/$VERSION-${REVISION:0:12}-${MANIFEST_SHA:0:12}"
host_root() {
  docker run --rm --privileged --pid=host --network=host -v /:/host \
    alpine:3.22 chroot /host "$@"
}
if host_root test -e "$target"; then
  host_root test -f "$target/release.json"
  [[ "$(host_root sha256sum "$target/release.json" | cut -d' ' -f1)" == "$MANIFEST_SHA" ]]
else
  host_root install -d -o root -g root -m 0755 /var/www/contextoctopus-autopilot/releases
  host_root install -d -o root -g root -m 0755 "$target"
  for name in install.sh release.json release.json.sig "$ARCHIVE"; do
    mode=0644; [[ "$name" == install.sh ]] && mode=0755
    host_root install -o root -g root -m "$mode" "$STAGE/$name" "$target/$name"
  done
fi
next=/var/www/contextoctopus-autopilot/.current.next
host_root ln -sfn "$target" "$next"
host_root mv -Tf "$next" /var/www/contextoctopus-autopilot/current
resolved="$(host_root readlink -f /var/www/contextoctopus-autopilot/current)"
[[ "$resolved" == "$target" ]]
printf 'Published OC Autopilot %s from %s\n' "$VERSION" "$REVISION"
REMOTE

printf 'Official OC Autopilot publication switched to %s (%s)\n' "$version" "$revision"

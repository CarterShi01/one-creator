#!/usr/bin/env bash
# Atomically publish one already signed hosting component directory to the official host.
set -Eeuo pipefail
umask 077

die() { printf 'hosting publication: %s\n' "$*" >&2; exit 1; }
[[ "${CONTEXTOCTOPUS_PUBLISH_HOSTING:-}" == YES ]] || \
  die 'set CONTEXTOCTOPUS_PUBLISH_HOSTING=YES for this production mutation'
[[ $# == 1 ]] || die 'usage: publish-hosting.sh /absolute/signed/release-directory'

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
directory="$(realpath -- "$1")"
host="${CONTEXTOCTOPUS_DEPLOY_HOST:-beijing-idea-factory}"
python="${CONTEXTOCTOPUS_BUILD_PYTHON:-/usr/bin/python3.12}"
[[ "$directory" == /* && -d "$directory" && ! -L "$directory" ]] || die 'release directory is invalid'
"$python" "$root/deployment/official/hosting_release.py" verify --directory "$directory" >/dev/null || \
  die 'local signed release verification failed'

readarray -t fields < <("$python" - "$directory/release.json" <<'PY'
import hashlib, json, sys
from pathlib import Path
path = Path(sys.argv[1]); value = json.loads(path.read_text())
print(value["version"]); print(value["source_revision"])
print(hashlib.sha256(path.read_bytes()).hexdigest())
for platform in sorted(value["artifacts"]): print(value["artifacts"][platform]["file"])
PY
)
version="${fields[0]}"; revision="${fields[1]}"; manifest_sha="${fields[2]}"
artifacts=("${fields[@]:3}")
[[ "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+(-[0-9A-Za-z]+(\.[0-9A-Za-z]+)*)?$ ]] || die 'unsafe version'
[[ "$revision" =~ ^[0-9a-f]{40}$ && "$manifest_sha" =~ ^[0-9a-f]{64}$ ]] || die 'unsafe release identity'
[[ "${#artifacts[@]}" -eq 4 ]] || die 'native platform matrix is incomplete'
for artifact in "${artifacts[@]}"; do
  [[ "$artifact" =~ ^oc-hosting-[0-9A-Za-z.-]+-(windows-x86_64|macos-arm64|linux-x86_64|linux-arm64)\.tar\.xz$ ]] || die 'unsafe native artifact name'
done

stage="$(ssh "$host" 'mktemp -d /home/deploy/oc-hosting-publication.XXXXXX')"
case "$stage" in /home/deploy/oc-hosting-publication.*) ;; *) die "unsafe remote stage: $stage" ;; esac
cleanup() {
  ssh "$host" "find '$stage' -mindepth 1 -delete && rmdir '$stage'" >/dev/null 2>&1 || true
}
trap cleanup EXIT
upload=("$directory/install.sh" "$directory/LATEST" "$directory/release.json"
        "$directory/release.json.sig")
for artifact in "${artifacts[@]}"; do upload+=("$directory/$artifact"); done
scp "${upload[@]}" "$host:$stage/"

ssh "$host" "STAGE='$stage' VERSION='$version' REVISION='$revision' MANIFEST_SHA='$manifest_sha' bash -s" <<'REMOTE'
set -Eeuo pipefail
[[ "$STAGE" == /home/deploy/oc-hosting-publication.* && "$VERSION" =~ ^[0-9A-Za-z.-]+$ \
  && "$REVISION" =~ ^[0-9a-f]{40}$ && "$MANIFEST_SHA" =~ ^[0-9a-f]{64}$ ]]
[[ "$(sha256sum "$STAGE/release.json" | cut -d' ' -f1)" == "$MANIFEST_SHA" ]]
python3 - "$STAGE" "$VERSION" "$REVISION" <<'PY'
import hashlib, json, os, sys
from pathlib import Path
root = Path(sys.argv[1])
version, revision = sys.argv[2:]
value = json.loads((root / "release.json").read_text())
assert value["version"] == version and value["source_revision"] == revision
assert value["schema"] == "oc.hosting-native-publication/1"
assert set(value["artifacts"]) == {"windows-x86_64", "macos-arm64", "linux-x86_64", "linux-arm64"}
names = {"install.sh", "LATEST", "release.json", "release.json.sig"}
for platform, row in value["artifacts"].items():
    name = row["file"]
    assert name == f"oc-hosting-{version}-{platform}.tar.xz"
    path = root / name
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    assert path.is_file() and not path.is_symlink()
    assert path.stat().st_size == row["size"] and digest == row["sha256"]
    assert row["protection"]["proprietary_native"] is True
    names.add(name)
assert (root / "release.json.sig").stat().st_size == 64
assert {path.name for path in root.iterdir()} == names
PY

target="/var/www/contextoctopus-hosting/releases/$VERSION-${REVISION:0:12}-${MANIFEST_SHA:0:12}"
host_root() {
  docker run --rm --privileged --pid=host --network=host -v /:/host \
    alpine:3.22 chroot /host "$@"
}
if host_root test -e "$target"; then
  host_root test -f "$target/release.json"
  [[ "$(host_root sha256sum "$target/release.json" | cut -d' ' -f1)" == "$MANIFEST_SHA" ]]
else
  host_root install -d -o root -g root -m 0755 /var/www/contextoctopus-hosting/releases
  host_root install -d -o root -g root -m 0755 "$target"
  for name in "$STAGE"/*; do
    name="${name##*/}"
    mode=0644; [[ "$name" == install.sh ]] && mode=0755
    host_root install -o root -g root -m "$mode" "$STAGE/$name" "$target/$name"
  done
fi
next=/var/www/contextoctopus-hosting/.current.next
host_root ln -sfn "$target" "$next"
host_root mv -Tf "$next" /var/www/contextoctopus-hosting/current
resolved="$(host_root readlink -f /var/www/contextoctopus-hosting/current)"
[[ "$resolved" == "$target" ]]
printf 'Published hosting component %s from %s\n' "$VERSION" "$REVISION"
REMOTE

printf 'Official hosting publication switched to %s (%s)\n' "$version" "$revision"

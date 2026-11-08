#!/usr/bin/env python3
"""Build the checksum-bound launcher for the Personal installer runtime."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from deployment.delivery import DeliveryPolicyError, parse_official_image

INSTALLER_BUILD_SCHEMA = "contextoctopus.personal-installer-build/1"
_VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?")


class PersonalInstallerBuildError(RuntimeError):
    """The immutable installer launcher cannot be assembled safely."""


_LAUNCHER = r'''#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

readonly CONTEXTOCTOPUS_INSTALLER_IMAGE='@@IMAGE@@'
readonly CONTEXTOCTOPUS_INSTALLER_VERSION='@@VERSION@@'
readonly CONTEXTOCTOPUS_DOCKER_SOCKET='/var/run/docker.sock'

die() {
  printf 'ContextOctopus installer: %s\n' "$*" >&2
  exit 1
}

need() {
  command -v "$1" >/dev/null 2>&1 || die "missing required command: $1"
}

safe_path() {
  local value="$1" label="$2"
  [[ "$value" == /* && "$value" != / ]] || die "$label must be an absolute non-root path"
  [[ "$value" != *$'\n'* && "$value" != *$'\r'* && "$value" != *:* && "$value" != *,* ]] || \
    die "$label contains unsupported characters"
}

prepare_owned_directory() {
  local value="$1" uid="$2" gid="$3"
  if [[ ! -d "$value" ]]; then
    if ! mkdir -p -- "$value" 2>/dev/null; then
      need sudo
      sudo install -d -o "$uid" -g "$gid" -m 0700 -- "$value"
    fi
  fi
  [[ -d "$value" && ! -L "$value" ]] || die "instance root must be a real directory"
  [[ "$(stat -c %u "$value")" == "$uid" ]] || die "instance root must be owned by the current user"
  (( (8#$(stat -c %a "$value") & 8#077) == 0 )) || die "instance root must not grant group or other access"
}

[[ "$(uname -s)" == Linux ]] || die "this release supports Linux and Windows through WSL2"
need docker
need stat
[[ -S "$CONTEXTOCTOPUS_DOCKER_SOCKET" ]] || die "local Docker socket is unavailable"

# Deployment is intentionally local-daemon-only. Ambient remote Docker
# selection must not turn a Personal install into a mutation on another host.
unset DOCKER_HOST DOCKER_CONTEXT
docker version >/dev/null 2>&1 || die "the current user cannot reach the local Docker engine"
docker compose version >/dev/null 2>&1 || die "Docker Compose v2 is unavailable"

readonly host_uid="$(id -u)"
readonly host_gid="$(id -g)"
readonly socket_gid="$(stat -c %g "$CONTEXTOCTOPUS_DOCKER_SOCKET")"
target=local
instance_root=''
instance_root_supplied=0
declare -a original=("$@")
declare -a readonly_paths=()
declare -a writable_paths=()
product_bridge=''
product_workdir=''
product_observe=0
product_existing=0

for ((index = 0; index < ${#original[@]}; index++)); do
  argument="${original[$index]}"
  case "$argument" in
    --target)
      ((++index < ${#original[@]})) || die "--target requires a value"
      target="${original[$index]}"
      ;;
    --target=*) target="${argument#*=}" ;;
    --instance-root)
      ((++index < ${#original[@]})) || die "--instance-root requires a value"
      instance_root="${original[$index]}"
      instance_root_supplied=1
      ;;
    --instance-root=*)
      instance_root="${argument#*=}"
      instance_root_supplied=1
      ;;
    --config|--backup-evidence|--release-archive|--release-dir|--managed-ingress-receipt)
      ((++index < ${#original[@]})) || die "$argument requires a value"
      readonly_paths+=("${original[$index]}")
      ;;
    --config=*|--backup-evidence=*|--release-archive=*|--release-dir=*|--managed-ingress-receipt=*)
      readonly_paths+=("${argument#*=}")
      ;;
    --release-destination)
      ((++index < ${#original[@]})) || die "--release-destination requires a value"
      writable_paths+=("${original[$index]}")
      ;;
    --release-destination=*) writable_paths+=("${argument#*=}") ;;
    --product-bridge)
      ((++index < ${#original[@]})) || die "--product-bridge requires a value"
      product_bridge="${original[$index]}"
      readonly_paths+=("$product_bridge")
      ;;
    --product-observe) product_observe=1 ;;
    --product-existing) product_existing=1 ;;
    --product-workdir)
      ((++index < ${#original[@]})) || die "--product-workdir requires a value"
      product_workdir="${original[$index]}"
      ;;
  esac
done

case "$target" in
  local) [[ -n "$instance_root" ]] || instance_root="${HOME:?}/.contextoctopus/instance" ;;
  recommended-cloud|existing-server) [[ -n "$instance_root" ]] || instance_root=/opt/contextoctopus ;;
  *) die "unsupported deployment target: $target" ;;
esac
safe_path "$instance_root" "instance root"
while [[ "$instance_root" == */ ]]; do
  instance_root="${instance_root%/}"
done
instance_mount="$instance_root"
mount_mode=''
pull_policy=always
if (( product_observe == 1 || product_existing == 1 )); then
  [[ -n "$product_bridge" ]] || die "observing an instance requires the owned product bridge"
  pull_policy=never
  if (( product_observe == 1 )); then
    while [[ ! -d "$instance_mount" && "$instance_mount" != / ]]; do
      instance_mount="$(dirname -- "$instance_mount")"
    done
    [[ -d "$instance_mount" && ! -L "$instance_mount" ]] || die "instance observation parent is unsafe"
    mount_mode=',readonly'
  else
    [[ -d "$instance_root" && ! -L "$instance_root" ]] || die "instance is not installed"
  fi
else
  prepare_owned_directory "$instance_root" "$host_uid" "$host_gid"
fi

declare -a run=(
  run --rm --init --pull "$pull_policy" --network host --read-only
  --security-opt no-new-privileges --cap-drop ALL
  --tmpfs /tmp:rw,noexec,nosuid,size=256m,mode=1777
  --user "$host_uid:$host_gid" --group-add "$socket_gid"
  --env HOME=/tmp/contextoctopus-home
  --mount "type=bind,src=$CONTEXTOCTOPUS_DOCKER_SOCKET,dst=$CONTEXTOCTOPUS_DOCKER_SOCKET"
  --mount "type=bind,src=$instance_mount,dst=$instance_mount$mount_mode"
)
[[ -t 0 && -t 1 ]] && run+=(-it) || run+=(-i)

if [[ -n "$product_workdir" ]]; then
  [[ -n "$product_bridge" ]] || die "product workdir requires the owned product bridge"
  safe_path "$product_workdir" "product workdir"
  prepare_owned_directory "$product_workdir" "$host_uid" "$host_gid"
  run+=(--mount "type=bind,src=$product_workdir,dst=$product_workdir")
fi

declare -A mounted_readonly=()
for value in "${readonly_paths[@]}"; do
  safe_path "$value" "installer input"
  parent="$(dirname -- "$value")"
  [[ -d "$parent" && ! -L "$parent" ]] || die "installer input parent is unavailable"
  # The Instance root is already mounted with the lifecycle command's required
  # access. A nested read-only bind (for example state/receipts when supplying
  # --backup-evidence) would shadow that writable tree and make the final
  # update/restore receipt impossible to commit after a successful cutover.
  if [[ -z "${mounted_readonly[$parent]+x}" \
        && "$parent" != "$instance_mount" \
        && "$parent" != "$instance_mount/"* ]]; then
    run+=(--mount "type=bind,src=$parent,dst=$parent,readonly")
    mounted_readonly[$parent]=1
  fi
done

declare -A mounted_writable=()
for value in "${writable_paths[@]}"; do
  safe_path "$value" "installer output"
  parent="$(dirname -- "$value")"
  mkdir -p -- "$parent" || die "installer output parent cannot be created"
  if [[ -z "${mounted_writable[$parent]+x}" \
        && "$parent" != "$instance_mount" \
        && "$parent" != "$instance_mount/"* ]]; then
    run+=(--mount "type=bind,src=$parent,dst=$parent")
    mounted_writable[$parent]=1
  fi
done

if (( instance_root_supplied == 0 )); then
  original+=(--instance-root "$instance_root")
fi

if [[ -n "$product_bridge" ]]; then
  [[ "${original[0]:-}" == product-rpc && -f "$product_bridge" && ! -L "$product_bridge" ]] || \
    die "product bridge requires the explicit product-rpc entry and an owned file"
  run+=(--entrypoint python)
  exec docker "${run[@]}" "$CONTEXTOCTOPUS_INSTALLER_IMAGE" -B "$product_bridge" --deployment-worker
fi

exec docker "${run[@]}" "$CONTEXTOCTOPUS_INSTALLER_IMAGE" "${original[@]}"
'''


def build_personal_installer(
    destination: Path,
    *,
    version: str,
    image: str,
) -> dict[str, object]:
    """Render one immutable, architecture-neutral Docker launcher."""
    if not destination.is_absolute() or destination == Path("/"):
        raise PersonalInstallerBuildError("installer destination must be absolute and non-root")
    if destination.exists() or destination.is_symlink():
        raise PersonalInstallerBuildError("installer destination must be absent")
    if not _VERSION.fullmatch(version):
        raise PersonalInstallerBuildError("installer version is invalid")
    try:
        parse_official_image("installer", image)
    except DeliveryPolicyError as error:
        raise PersonalInstallerBuildError(str(error)) from error
    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        source = _LAUNCHER.replace("@@IMAGE@@", image).replace("@@VERSION@@", version)
        destination.write_text(source, encoding="utf-8", newline="\n")
        os.chmod(destination, 0o700)
        digest = hashlib.sha256(destination.read_bytes()).hexdigest()
    except OSError as error:
        try:
            if destination.is_file() or destination.is_symlink():
                destination.unlink()
        except OSError:
            pass
        raise PersonalInstallerBuildError("installer assembly failed") from error
    return {
        "schema": INSTALLER_BUILD_SCHEMA,
        "ok": True,
        "version": version,
        "image": image,
        "sha256": digest,
        "destination": str(destination),
        "platforms": ["linux/amd64", "linux/arm64"],
        "delivery": "checksum-bound-launcher-to-digest-pinned-runtime",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--destination", type=Path, required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--image", required=True)
    args = parser.parse_args(argv)
    try:
        result = build_personal_installer(
            args.destination,
            version=args.version,
            image=args.image,
        )
    except PersonalInstallerBuildError as error:
        print(json.dumps({
            "schema": INSTALLER_BUILD_SCHEMA,
            "ok": False,
            "reason": str(error),
        }, sort_keys=True))
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

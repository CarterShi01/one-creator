#!/usr/bin/env python3
"""Prepare the website's Linux entry only from a publicly verified Personal release."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from deployment.public_oci import PublicOciError, verify_publication_images
from deployment.release_host import (
    DEFAULT_PUBLIC_BASE_URL,
    ReleaseHostError,
    verify_publication,
    verify_receipt,
)

SCHEMA = "oc.server-acquisition/1"
OFFICIAL_ORIGINS = {
    "https://oc.enjoyapier.cloud",
    "https://contextoctopus.com",
    "https://www.contextoctopus.com",
}

_BOOTSTRAP = r'''#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
die() { printf 'OC Linux setup: %s\n' "$*" >&2; exit 1; }
need() { command -v "$1" >/dev/null 2>&1 || die "Missing $1. Prepare the server prerequisites first."; }
[[ "$(uname -s)" == Linux ]] || die "This installs an OC center on Linux, not a Windows/Mac desktop."
(( EUID != 0 )) || die "Run as a non-root user with explicit local Docker access, not with sudo."
case "$(uname -m)" in x86_64|amd64|aarch64|arm64) ;; *) die "Supported CPUs: amd64 and arm64." ;; esac
for command in curl sha256sum stat mktemp docker; do need "$command"; done
operation="${1:-install}"
if (( $# )); then shift; fi
case "$operation" in
  install|connection|status|finish-setup|doctor|diagnostics|ingress-plan|backup|restore|restore-cutover|update|rollback) ;;
  *) die "Unknown operation. Use install, connection, status or finish-setup." ;;
esac
instance_root=/opt/contextoctopus
arguments=("$@")
for ((index = 0; index < ${#arguments[@]}; index++)); do
  case "${arguments[$index]}" in
    --instance-root)
      ((++index < ${#arguments[@]})) || die "--instance-root requires a value."
      instance_root="${arguments[$index]}" ;;
    --instance-root=*) instance_root="${arguments[$index]#*=}" ;;
  esac
done
if [[ "$operation" == install ]]; then
  [[ -r /dev/tty && -w /dev/tty ]] || die "An interactive SSH terminal is required. For unattended setup, use the verified installer with --model-config."
  if ! { true </dev/tty; } 2>/dev/null; then die "No controlling terminal. Run this command in an interactive SSH session."; fi
  printf '%s\n' 'OC center · Linux · @@VERSION@@' \
    'Requires local Docker/Compose and your own HTTPS edge -> 127.0.0.1:8787.' \
    'Your existing proxy, firewall and other applications will not be changed.' >&2
fi
[[ "${HOME:-}" == /* && "$HOME" != / ]] || die "HOME must be an absolute user directory."
cache="$HOME/.contextoctopus"
for directory in "$cache" "$cache/installer-cache" "$cache/installer-cache/@@VERSION@@"; do
  [[ ! -L "$directory" ]] || die "Installer cache must not contain symlinks."
  if [[ ! -e "$directory" ]]; then mkdir -m 700 -- "$directory"; fi
  [[ -d "$directory" && "$(stat -c %u "$directory")" == "$(id -u)" ]] || die "Installer cache must belong to the current user."
  (( (8#$(stat -c %a "$directory") & 8#077) == 0 )) || die "Installer cache must be owner-only."
done
installer="$cache/installer-cache/@@VERSION@@/contextoctopus-installer"
verify() {
  [[ -f "$1" && ! -L "$1" && "$(stat -c %h "$1")" == 1 && "$(stat -c %u "$1")" == "$(id -u)" ]] || die "Installer is not one owned regular file."
  [[ "$(stat -c %s "$1")" == '@@SIZE@@' ]] || die "Installer size changed."
  printf '%s  %s\n' '@@SHA256@@' "$1" | sha256sum --check --status - || die "Installer checksum verification failed."
}
if [[ -e "$installer" || -L "$installer" ]]; then
  verify "$installer"
else
  temporary="$(mktemp "$cache/installer-cache/@@VERSION@@/.download.XXXXXXXX")"
  trap 'rm -f -- "$temporary"' EXIT
  code="$(curl --fail --show-error --silent --proto '=https' --tlsv1.2 \
    --max-time 120 --max-filesize @@SIZE@@ --output "$temporary" --write-out '%{http_code}' \
    '@@INSTALLER_URL@@')" || die "The approved installer could not be downloaded."
  [[ "$code" == 200 ]] || die "Installer redirects and non-200 responses are not accepted."
  verify "$temporary"
  chmod 700 -- "$temporary"
  ln -- "$temporary" "$installer" || die "Installer cache changed concurrently; retry after reviewing it."
  rm -f -- "$temporary"
  trap - EXIT
fi
printf 'Maintenance: bash %q connection --target existing-server --instance-root %q\n' "$installer" "$instance_root" >&2
if [[ "$operation" == install ]]; then
  exec bash "$installer" install --target existing-server \
    --release-url '@@RELEASE_URL@@' --official-home '@@OFFICIAL_ORIGIN@@' \
    --terminal-setup --no-open-browser --apply "$@" </dev/tty
fi
exec bash "$installer" "$operation" --target existing-server "$@"
'''


def official_origin(value: str) -> str:
    normalized = value.rstrip("/")
    if normalized not in OFFICIAL_ORIGINS or value not in {normalized, normalized + "/"}:
        raise ReleaseHostError("official origin must be an approved OC HTTPS origin")
    return normalized


def render_bootstrap(receipt: dict, installer_size: int, origin: str) -> bytes:
    """Bind the thin entry to the exact receiver-verified installer."""
    origin = official_origin(origin)
    version = receipt["version"]
    digest = receipt["installer_sha256"]
    if not re.fullmatch(r"\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?", version):
        raise ReleaseHostError("installer version is invalid")
    if not re.fullmatch(r"[a-f0-9]{64}", digest) or not 0 < installer_size <= 1024 * 1024:
        raise ReleaseHostError("installer checksum or size is invalid")
    for key in ("installer_url", "release_url"):
        value = receipt[key]
        parsed = urlsplit(value)
        if (
            parsed.scheme != "https"
            or parsed.hostname not in {"oc.enjoyapier.cloud", "releases.contextoctopus.com"}
            or parsed.username or parsed.password or parsed.query or parsed.fragment
            or parsed.port not in {None, 443}
            or (parsed.hostname == "oc.enjoyapier.cloud" and not parsed.path.startswith("/releases/personal/"))
            or not re.fullmatch(r"[A-Za-z0-9:/._-]+", value)
        ):
            raise ReleaseHostError("installer inputs must use the approved release host")
    substitutions = {
        "@@VERSION@@": version,
        "@@SIZE@@": str(installer_size),
        "@@SHA256@@": digest,
        "@@INSTALLER_URL@@": receipt["installer_url"],
        "@@RELEASE_URL@@": receipt["release_url"],
        "@@OFFICIAL_ORIGIN@@": origin,
    }
    source = _BOOTSTRAP
    for token, value in substitutions.items():
        source = source.replace(token, value)
    return source.encode("utf-8")


def prepare_acquisition(
    receipt_path: Path,
    package_path: Path,
    destination: Path,
    *,
    origin: str,
    public_base_url: str = DEFAULT_PUBLIC_BASE_URL,
) -> dict:
    """Run the real public gates before atomically creating website inputs."""
    origin = official_origin(origin)
    if not destination.is_absolute() or destination.exists() or destination.is_symlink():
        raise ReleaseHostError("website acquisition destination must be absent and absolute")
    receipt = verify_receipt(receipt_path, package_path, public_base_url=public_base_url)
    public = verify_publication(receipt_path, package_path, public_base_url=public_base_url)
    images = verify_publication_images(package_path)
    installer = next(row for row in public["artifacts"] if row["url"] == receipt["installer_url"])
    script = render_bootstrap(receipt, installer["size"], origin)
    catalog = {
        "schema": SCHEMA,
        "status": "available",
        "reason": None,
        "version": receipt["version"],
        "official_origin": origin,
        "command": f"curl -fsSL {origin}/install.sh | bash",
        "installer": {"url": receipt["installer_url"], "sha256": receipt["installer_sha256"], "size": installer["size"]},
        "release": {"url": receipt["release_url"], "sha256": receipt["release_sha256"]},
        "bootstrap": {"sha256": hashlib.sha256(script).hexdigest(), "size": len(script)},
        "cloud": {"status": "coming-soon"},
    }
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".oc-server-entry-", dir=destination.parent) as raw:
        staging = Path(raw) / "entry"
        staging.mkdir()
        (staging / "install.sh").write_bytes(script)
        (staging / "catalog.json").write_text(json.dumps(catalog, indent=2) + "\n", encoding="utf-8", newline="\n")
        (staging / "verification.json").write_text(
            json.dumps({"publication": public, "images": images}, indent=2) + "\n",
            encoding="utf-8", newline="\n",
        )
        os.rename(staging, destination)
    return catalog


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipt", type=Path, required=True)
    parser.add_argument("--package", type=Path, required=True)
    parser.add_argument("--destination", type=Path, required=True)
    parser.add_argument("--official-origin", default="https://oc.enjoyapier.cloud")
    parser.add_argument("--public-base-url", default=DEFAULT_PUBLIC_BASE_URL)
    args = parser.parse_args(argv)
    try:
        catalog = prepare_acquisition(
            args.receipt, args.package, args.destination,
            origin=args.official_origin, public_base_url=args.public_base_url,
        )
    except (ReleaseHostError, PublicOciError, OSError, ValueError) as error:
        print(json.dumps({"schema": SCHEMA, "status": "unavailable", "reason": str(error)}), file=sys.stderr)
        return 1
    print(json.dumps(catalog))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

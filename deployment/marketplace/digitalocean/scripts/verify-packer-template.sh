#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

readonly PACKER_VERSION=1.16.2
readonly PACKER_SHA256=abbfe0cf74985084112659b53e3565f264f70a20914c3b7c4f789f54f61c2414
readonly SCRIPT_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
work_root="$(mktemp -d)"
trap 'find "$work_root" -mindepth 1 -delete; rmdir "$work_root"' EXIT

curl --fail --show-error --silent --location --proto '=https' --tlsv1.2 \
  "https://releases.hashicorp.com/packer/$PACKER_VERSION/packer_${PACKER_VERSION}_linux_amd64.zip" \
  -o "$work_root/packer.zip"
printf '%s  %s\n' "$PACKER_SHA256" "$work_root/packer.zip" | sha256sum --check
unzip -q "$work_root/packer.zip" -d "$work_root/bin"
readonly PACKER="$work_root/bin/packer"

"$PACKER" version | grep -Fq "Packer v$PACKER_VERSION"
"$PACKER" fmt -check -diff "$SCRIPT_ROOT/marketplace.pkr.hcl"
PACKER_PLUGIN_PATH="$work_root/plugins" "$PACKER" init "$SCRIPT_ROOT/marketplace.pkr.hcl"

install -d -m 0700 "$work_root/inputs"
touch "$work_root/inputs/host.tar.gz" "$work_root/inputs/installer" "$work_root/inputs/release.tar.gz"
PACKER_PLUGIN_PATH="$work_root/plugins" "$PACKER" validate \
  -var digitalocean_api_token=offline-validation-only \
  -var source_revision=1111111111111111111111111111111111111111 \
  -var image_version=0.0.0-contract \
  -var official_home=https://contextoctopus.com \
  -var host_bundle_path="$work_root/inputs/host.tar.gz" \
  -var host_bundle_sha256=1111111111111111111111111111111111111111111111111111111111111111 \
  -var installer_path="$work_root/inputs/installer" \
  -var installer_sha256=2222222222222222222222222222222222222222222222222222222222222222 \
  -var release_archive_path="$work_root/inputs/release.tar.gz" \
  -var release_sha256=3333333333333333333333333333333333333333333333333333333333333333 \
  "$SCRIPT_ROOT/marketplace.pkr.hcl"

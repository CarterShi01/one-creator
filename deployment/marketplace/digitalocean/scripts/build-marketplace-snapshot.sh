#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

readonly PACKER_VERSION=1.16.2
readonly PACKER_SHA256=abbfe0cf74985084112659b53e3565f264f70a20914c3b7c4f789f54f61c2414
readonly SCRIPT_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"

die() {
  printf 'ContextOctopus Marketplace build: %s\n' "$*" >&2
  exit 1
}

require_environment() {
  local name="$1"
  [[ -n "${!name:-}" ]] || die "missing required build input: $name"
}

[[ "${CONTEXTOCTOPUS_CREATE_BILLABLE_SNAPSHOT:-}" = YES ]] || \
  die 'set CONTEXTOCTOPUS_CREATE_BILLABLE_SNAPSHOT=YES to authorize a billable build Droplet and snapshot'
for variable in DIGITALOCEAN_API_TOKEN SOURCE_REVISION IMAGE_VERSION OFFICIAL_HOME HOST_BUNDLE_PATH INSTALLER_PATH RELEASE_ARCHIVE_PATH; do
  require_environment "$variable"
done
[[ "$SOURCE_REVISION" =~ ^[0-9a-f]{40}$ ]] || die 'source revision is invalid'

for variable in HOST_BUNDLE_PATH INSTALLER_PATH RELEASE_ARCHIVE_PATH; do
  value="${!variable}"
  [[ "$value" = /* && -f "$value" && ! -L "$value" ]] || die "$variable must be an absolute regular file"
done
readonly HOST_BUNDLE_SHA256="$(sha256sum "$HOST_BUNDLE_PATH" | cut -d' ' -f1)"
readonly INSTALLER_SHA256="$(sha256sum "$INSTALLER_PATH" | cut -d' ' -f1)"
readonly RELEASE_SHA256="$(sha256sum "$RELEASE_ARCHIVE_PATH" | cut -d' ' -f1)"
readonly PACKER_MANIFEST="$SCRIPT_ROOT/manifest.json"
[[ ! -e "$PACKER_MANIFEST" && ! -L "$PACKER_MANIFEST" ]] || \
  die 'remove the previous ignored Packer manifest before building another snapshot'

work_root="$(mktemp -d)"
cleanup_build_tools() {
  code=$?
  trap - EXIT
  find "$work_root" -mindepth 1 -delete
  rmdir "$work_root"
  exit "$code"
}
trap cleanup_build_tools EXIT

curl --fail --show-error --silent --location --proto '=https' --tlsv1.2 \
  "https://releases.hashicorp.com/packer/$PACKER_VERSION/packer_${PACKER_VERSION}_linux_amd64.zip" \
  -o "$work_root/packer.zip"
printf '%s  %s\n' "$PACKER_SHA256" "$work_root/packer.zip" | sha256sum --check
unzip -q "$work_root/packer.zip" -d "$work_root/bin"
readonly PACKER="$work_root/bin/packer"
readonly PACKER_PLUGIN_PATH="$work_root/plugins"
export PACKER_PLUGIN_PATH

"$PACKER" fmt -check -diff "$SCRIPT_ROOT/marketplace.pkr.hcl"
"$PACKER" init "$SCRIPT_ROOT/marketplace.pkr.hcl"
"$PACKER" build -color=false \
  -var source_revision="$SOURCE_REVISION" \
  -var image_version="$IMAGE_VERSION" \
  -var official_home="$OFFICIAL_HOME" \
  -var host_bundle_path="$HOST_BUNDLE_PATH" \
  -var host_bundle_sha256="$HOST_BUNDLE_SHA256" \
  -var installer_path="$INSTALLER_PATH" \
  -var installer_sha256="$INSTALLER_SHA256" \
  -var release_archive_path="$RELEASE_ARCHIVE_PATH" \
  -var release_sha256="$RELEASE_SHA256" \
  "$SCRIPT_ROOT/marketplace.pkr.hcl"

snapshot_artifact="$(jq -er '.builds[-1].artifact_id' "$PACKER_MANIFEST")"
[[ "$snapshot_artifact" =~ ^digitalocean:[0-9]+$ ]] || die 'Packer manifest did not contain a DigitalOcean snapshot'
snapshot_id="${snapshot_artifact#digitalocean:}"
if [[ -n "${GITHUB_OUTPUT:-}" ]]; then
  printf 'snapshot_id=%s\n' "$snapshot_id" >>"$GITHUB_OUTPUT"
  printf 'manifest_path=%s\n' "$PACKER_MANIFEST" >>"$GITHUB_OUTPUT"
fi
printf 'ContextOctopus DigitalOcean snapshot created: %s\n' "$snapshot_id"

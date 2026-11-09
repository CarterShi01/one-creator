#!/usr/bin/env bash
# Build, mirror, sign and optionally publish one official Personal release.
set -Eeuo pipefail
umask 077

die() {
  printf 'ContextOctopus official release: %s\n' "$*" >&2
  exit 1
}

[[ "${CONTEXTOCTOPUS_BUILD_OFFICIAL_RELEASE:-}" == YES ]] || \
  die 'set CONTEXTOCTOPUS_BUILD_OFFICIAL_RELEASE=YES for this registry mutation'
[[ $# == 1 ]] || die 'usage: build-official-release.sh <semver>'
version="$1"
[[ "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+(-[0-9A-Za-z.-]+)?$ ]] || die 'invalid version'
[[ -n "${CONTEXTOCTOPUS_RECOVERY_TESTED_AT:-}" ]] || \
  die 'CONTEXTOCTOPUS_RECOVERY_TESTED_AT is required; do not infer recovery evidence'

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo_root="$(cd "$here/../.." && pwd)"
cd "$repo_root"
python="$repo_root/.venv/bin/python"
push_registry="${CONTEXTOCTOPUS_PUSH_REGISTRY:-127.0.0.1:5500}"
signing_key="${CONTEXTOCTOPUS_RELEASE_SIGNING_KEY:-/home/claude-user/.local/share/contextoctopus-release/signing/release-v1.pem}"
output_root="${CONTEXTOCTOPUS_RELEASE_OUTPUT_ROOT:-$repo_root/dist/official/$version}"
official_registry=oc.enjoyapier.cloud

[[ "$output_root" == /* && "$output_root" != / && ! -e "$output_root" && ! -L "$output_root" ]] || \
  die 'release output root must be one absent absolute non-root path'
[[ "$signing_key" == /* && -f "$signing_key" && ! -L "$signing_key" ]] || \
  die 'release signing key is unavailable'
for command in curl docker git sha256sum tar; do
  command -v "$command" >/dev/null 2>&1 || die "missing required command: $command"
done
[[ -x "$python" ]] || die 'the locked project Python environment is unavailable'
[[ "$(git -C "$repo_root" branch --show-current)" == master ]] || die 'official releases require master'
[[ -z "$(git -C "$repo_root" status --porcelain)" ]] || die 'official releases require a clean worktree'
revision="$(git -C "$repo_root" rev-parse HEAD)"
[[ "$revision" =~ ^[0-9a-f]{40}$ ]] || die 'source revision is not a full Git commit'
created_at="$(date -u +%Y-%m-%dT%H:%M:%SZ)"

case "$push_registry" in
  127.0.0.1:*|localhost:*) ;;
  *) die 'push registry must be an SSH-forwarded loopback endpoint' ;;
esac
curl --fail --silent --show-error --max-time 10 "http://$push_registry/v2/" >/dev/null || \
  die 'SSH-forwarded registry is not ready'
curl --fail --silent --show-error --head --max-time 10 "https://$official_registry/v2/" \
  | tr -d '\r' \
  | grep -Eiq '^Docker-Distribution-Api-Version:[[:space:]]*registry/2\.0$' || \
    die 'official anonymous registry is not ready'

mkdir -p "$output_root/metadata" "$output_root/candidate"

metadata_digest() {
  "$python" - "$1" <<'PY'
import json
import re
import sys
from pathlib import Path

document = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
digest = document.get("containerimage.digest")
if not isinstance(digest, str) or re.fullmatch(r"sha256:[0-9a-f]{64}", digest) is None:
    raise SystemExit("build metadata has no canonical image digest")
print(digest)
PY
}

build_image() {
  local name="$1" dockerfile="$2"
  shift 2
  local repository="contextoctopus/personal/$name"
  local metadata="$output_root/metadata/$name.json"
  docker buildx build \
    --file "$repo_root/$dockerfile" \
    --platform linux/amd64,linux/arm64 \
    --push \
    --sbom=true \
    --provenance=mode=max \
    --tag "$push_registry/$repository:build-${revision:0:12}" \
    --metadata-file "$metadata" \
    --build-arg "SOURCE_REVISION=$revision" \
    "$@" \
    "$repo_root" >&2
  metadata_digest "$metadata"
}

build_official_identity() {
  local repository="contextoctopus/official/identity"
  local metadata="$output_root/metadata/official-identity.json"
  docker buildx build \
    --file "$repo_root/official/identity/Dockerfile" \
    --platform linux/amd64,linux/arm64 \
    --push \
    --sbom=true \
    --provenance=mode=max \
    --tag "$push_registry/$repository:build-${revision:0:12}" \
    --metadata-file "$metadata" \
    --build-arg "SOURCE_REVISION=$revision" \
    "$repo_root/official/identity" >&2
  metadata_digest "$metadata"
}

mirror_image() {
  local name="$1" source="$2"
  local repository="contextoctopus/mirror/$name"
  local tag="$push_registry/$repository:upstream-${source##*sha256:}"
  docker buildx imagetools create --tag "$tag" "$source" >/dev/null
  docker buildx imagetools inspect "$tag" --format '{{json .Manifest}}' \
    > "$output_root/metadata/$name.json"
  "$python" - "$output_root/metadata/$name.json" <<'PY'
import json
import re
import sys
from pathlib import Path

digest = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")).get("digest")
if not isinstance(digest, str) or re.fullmatch(r"sha256:[0-9a-f]{64}", digest) is None:
    raise SystemExit("mirrored image has no canonical digest")
print(digest)
PY
}

"$python" distribution/package/build_omnigent_runtime.py >&2
official_identity_digest="$(build_official_identity)"
official_identity_image="$official_registry/contextoctopus/official/identity@$official_identity_digest"
oc_app_digest="$(build_image oc-app deployment/server/oc-app.Dockerfile)"
edge_digest="$(build_image edge deployment/server/edge.Dockerfile)"
# These audited build bases already live in the OC-owned registry. Rebuilding a
# customer release must not reintroduce a GitHub/GHCR acquisition path.
omnigent_base_digest=sha256:9a964b9eb9c60122faf4f1fbbcd8e4284029978467dd3056871828c5df5e042f
uv_base_digest=sha256:4de5495181a281bc744845b9579acf7b221d6791f99bcc211b9ec13f417c2853
for image in \
  "$official_registry/contextoctopus/mirror/omnigent-server@$omnigent_base_digest" \
  "$official_registry/contextoctopus/mirror/uv@$uv_base_digest"; do
  docker buildx imagetools inspect "$image" >/dev/null 2>&1 || \
    die "official build base is unavailable: $image"
done
omnigent_digest="$(build_image omnigent hands/providers/omnigent/server.Dockerfile)"
work_automation_digest="$(build_image work-automation automation/runtime/Dockerfile)"
kanboard_digest="$(mirror_image kanboard 'kanboard/kanboard@sha256:e9dc25fa37246a89a9b353b5657222961bd221afa463c32112307bc0385cca29')"
postgres_digest="$(mirror_image postgres 'postgres:16-alpine@sha256:aa6cb33cf4c19c765cefcf48d96176258800870a9a1e930ad126200f9d825139')"

# The installer build reads the already-public official OC App image. No
# customer-facing reference points at the loopback publication transport.
oc_app_image="$official_registry/contextoctopus/personal/oc-app@$oc_app_digest"
for attempt in 1 2 3 4 5 6; do
  docker buildx imagetools inspect "$oc_app_image" >/dev/null 2>&1 && break
  [[ "$attempt" != 6 ]] || die 'official OC App image did not become readable'
  sleep 3
done
installer_digest="$(build_image installer deployment/server/installer.Dockerfile \
  --build-arg "OC_APP_IMAGE=$oc_app_image")"
installer_image="$official_registry/contextoctopus/personal/installer@$installer_digest"
for attempt in 1 2 3 4 5 6; do
  docker buildx imagetools inspect "$installer_image" >/dev/null 2>&1 && break
  [[ "$attempt" != 6 ]] || die 'official installer image did not become readable'
  sleep 3
done
for attempt in 1 2 3 4 5 6; do
  docker buildx imagetools inspect "$official_identity_image" >/dev/null 2>&1 && break
  [[ "$attempt" != 6 ]] || die 'official identity image did not become readable'
  sleep 3
done
"$python" "$repo_root/deployment/public_oci.py" \
  --image-name official-identity \
  --image-reference "$official_identity_image" >/dev/null
printf '%s\n' "$official_identity_image" > "$output_root/official-home-image.txt"
installer_probe="$(mktemp -d /tmp/contextoctopus-installer-probe.XXXXXX)"
cleanup_installer_probe() {
  find "$installer_probe" -mindepth 1 -delete >/dev/null 2>&1 || true
  rmdir "$installer_probe" >/dev/null 2>&1 || true
}
trap cleanup_installer_probe EXIT
chmod 0755 "$installer_probe"
docker run --rm --pull always --network none --read-only \
  --mount "type=bind,src=$installer_probe,dst=/opt/contextoctopus" \
  "$installer_image" --help >/dev/null
cleanup_installer_probe
trap - EXIT

release_root="$output_root/release"
"$python" "$repo_root/deployment/build_personal_release.py" \
  --destination "$release_root" \
  --version "$version" \
  --created-at "$created_at" \
  --recovery-tested-at "$CONTEXTOCTOPUS_RECOVERY_TESTED_AT" \
  --edge-image "$official_registry/contextoctopus/personal/edge@$edge_digest" \
  --oc-app-image "$oc_app_image" \
  --kanboard-image "$official_registry/contextoctopus/mirror/kanboard@$kanboard_digest" \
  --omnigent-image "$official_registry/contextoctopus/personal/omnigent@$omnigent_digest" \
  --postgres-image "$official_registry/contextoctopus/mirror/postgres@$postgres_digest" \
  --work-automation-image "$official_registry/contextoctopus/personal/work-automation@$work_automation_digest"
"$python" -m deployment.signature sign \
  --release-dir "$release_root" \
  --private-key "$signing_key"

archive="$output_root/candidate/contextoctopus-personal-$version.tar.gz"
tar --sort=name --owner=0 --group=0 --numeric-owner --mtime='UTC 2020-01-01' \
  -C "$release_root" -czf "$archive" \
  compose.yaml config.schema.json release.json release.signature.json
installer="$output_root/candidate/contextoctopus-installer-$version"
"$python" "$repo_root/deployment/build_personal_installer.py" \
  --destination "$installer" \
  --version "$version" \
  --image "$official_registry/contextoctopus/personal/installer@$installer_digest"
(
  cd "$output_root/candidate"
  sha256sum "$(basename "$archive")" > "$(basename "$archive").sha256"
  sha256sum "$(basename "$installer")" > "$(basename "$installer").sha256"
)

publication="$output_root/contextoctopus-publication-$version.tar.gz"
"$python" "$repo_root/deployment/release_host.py" build \
  --candidate-dir "$output_root/candidate" \
  --destination "$publication" \
  --version "$version" \
  --source-revision "$revision" \
  --created-at "$created_at"
sha256sum "$publication" > "$publication.sha256"
"$python" "$repo_root/deployment/public_oci.py" --publication-package "$publication"

if [[ "${CONTEXTOCTOPUS_PUBLISH_RELEASE_FILES:-}" == YES ]]; then
  export CONTEXTOCTOPUS_PUBLISH_OFFICIAL_RELEASE=YES
  export RELEASE_PUBLICATION_PACKAGE_PATH="$publication"
  export RELEASE_PUBLICATION_RECEIPT_PATH="$output_root/contextoctopus-publication-$version.receipt.json"
  "$here/publish-package.sh"
fi

printf 'Official release candidate ready: %s\n' "$publication"
printf 'Official identity image ready: %s\n' "$official_identity_image"

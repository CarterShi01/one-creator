#!/usr/bin/env bash
# Build one signed OC runtime release on the controlled release machine.
#
#   CONTEXTOCTOPUS_BUILD_OFFICIAL_RELEASE=YES \
#     deployment/official/build-official-release.sh <semver>
#
# Produces, under dist/official/<semver>/:
#   bundles/<platform>/      the runtime bundle for linux-x86_64 and linux-arm64
#   candidate/               release.json, release.json.sig and both archives
#   publication.tar          what publish-package.sh sends to the release host
#
# The release is the same runtime the desktop application bundles; there are
# no container images and no registry.  Nothing here mutates a remote host.
set -Eeuo pipefail
umask 077

die() {
  printf 'OC official release: %s\n' "$*" >&2
  exit 1
}

[[ "${CONTEXTOCTOPUS_BUILD_OFFICIAL_RELEASE:-}" == YES ]] || \
  die 'set CONTEXTOCTOPUS_BUILD_OFFICIAL_RELEASE=YES to build a signed release'
[[ $# == 1 ]] || die 'usage: build-official-release.sh <semver>'
version="$1"
[[ "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+(-[0-9A-Za-z]+(\.[0-9A-Za-z]+)*)?$ ]] || die 'invalid version'

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo_root="$(cd "$here/../.." && pwd)"
cd "$repo_root"
python="$repo_root/.venv/bin/python"
signing_key="${CONTEXTOCTOPUS_RELEASE_SIGNING_KEY:-/home/claude-user/.local/share/contextoctopus-release/signing/release-v1.pem}"
output_root="${CONTEXTOCTOPUS_RELEASE_OUTPUT_ROOT:-$repo_root/dist/official/$version}"
# Optional: a built Omnigent Workbench web UI (the wheel ships none).
workbench_dist="${OC_OMNIGENT_WEB_DIST:-}"

[[ "$output_root" == /* && "$output_root" != / && ! -e "$output_root" && ! -L "$output_root" ]] || \
  die 'release output root must be one absent absolute non-root path'
[[ "$signing_key" == /* && -f "$signing_key" && ! -L "$signing_key" ]] || \
  die 'release signing key is unavailable'
for command in git npm uv sha256sum tar; do
  command -v "$command" >/dev/null 2>&1 || die "missing required command: $command"
done
[[ -x "$python" ]] || die 'the locked project Python environment is unavailable'
[[ "$(git -C "$repo_root" branch --show-current)" == master ]] || die 'official releases require master'
[[ -z "$(git -C "$repo_root" status --porcelain)" ]] || die 'official releases require a clean worktree'
revision="$(git -C "$repo_root" rev-parse HEAD)"
[[ "$revision" =~ ^[0-9a-f]{40}$ ]] || die 'source revision is not a full Git commit'
release_id="$version-${revision:0:12}"

"$python" ops/source_manager.py prepare --id contexture >&2
"$python" distribution/package/build_omnigent_runtime.py >&2

# The Web Workspace every Instance serves from its own address.
for package in frontend/workspace frontend/web; do
  npm ci --prefix "$package" --no-audit --no-fund >&2
done
npm --prefix frontend/web run build >&2
[[ -f frontend/web/dist/index.html ]] || die 'the Web Workspace build produced no index.html'

mkdir -p "$output_root/bundles" "$output_root/candidate"
workbench_args=()
if [[ -n "$workbench_dist" ]]; then
  [[ -f "$workbench_dist/index.html" ]] || die 'OC_OMNIGENT_WEB_DIST has no index.html'
  workbench_args=(--omnigent-web-dist "$workbench_dist")
else
  printf 'OC official release: WARNING: no Workbench web build (OC_OMNIGENT_WEB_DIST); the Workbench page will be API-only.\n' >&2
fi

for platform in linux-x86_64 linux-arm64; do
  "$python" deployment/native/build_bundle.py \
    --output "$output_root/bundles/$platform" \
    --platform "$platform" \
    --release-id "$release_id" \
    --web-dist "$repo_root/frontend/web/dist" \
    "${workbench_args[@]}" >&2
  "$python" tools/verification/product_artifact_gate.py \
    --directory "$output_root/bundles/$platform/product" >&2
  "$python" tools/verification/product_artifact_gate.py \
    --bundle-directory "$output_root/bundles/$platform" >&2
  "$python" deployment/native/release.py package \
    --bundle "$output_root/bundles/$platform" \
    --platform "$platform" \
    --version "$version" \
    --output "$output_root/candidate" >&2
done

"$python" deployment/native/release.py sign \
  --release-dir "$output_root/candidate" \
  --version "$version" \
  --source-revision "$revision" \
  --private-key "$signing_key" >&2

"$python" deployment/release_host.py build \
  --candidate-dir "$output_root/candidate" \
  --destination "$output_root/publication.tar"

printf '\nBuilt %s.\nNext:\n' "$release_id" >&2
printf '  1. RELEASE_PUBLICATION_PACKAGE_PATH=%s deployment/official/publish-package.sh\n' "$output_root/publication.tar" >&2
printf '  2. deployment/official/publish-personal-offer.sh <receipt> %s\n' "$output_root/publication.tar" >&2

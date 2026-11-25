#!/usr/bin/env bash
# Build and sign the self-contained native hosting component for all four platforms.
set -Eeuo pipefail
umask 077

die() { printf 'hosting release: %s\n' "$*" >&2; exit 1; }
[[ "${CONTEXTOCTOPUS_BUILD_HOSTING_RELEASE:-}" == YES ]] || \
  die 'set CONTEXTOCTOPUS_BUILD_HOSTING_RELEASE=YES to build a signed release'

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "$here/../.." && pwd)"
cd "$root"
python="${CONTEXTOCTOPUS_BUILD_PYTHON:-/usr/bin/python3.12}"
key="${CONTEXTOCTOPUS_RELEASE_SIGNING_KEY:-/home/claude-user/.local/share/contextoctopus-release/signing/release-v1.pem}"
version="$($python -c 'import hosting.oc_hosting as p; print(p.__version__)')"
adapters="${OC_HOSTING_ADAPTERS:-}"

[[ -x "$python" && "$($python -c 'import sys; print(".".join(map(str, sys.version_info[:2])))')" == 3.12 ]] || die 'Python 3.12 is required'
[[ -f "$key" && ! -L "$key" ]] || die 'release signing key is unavailable'
[[ "$(git branch --show-current)" == master && -z "$(git status --porcelain)" ]] || die 'build requires a clean master'
revision="$(git rev-parse HEAD)"
output="${CONTEXTOCTOPUS_HOSTING_OUTPUT_ROOT:-$root/dist/official/hosting/$version-${revision:0:12}}"
cache="${CONTEXTOCTOPUS_NATIVE_CACHE:-$root/.gen/native-cache}"
uv="${CONTEXTOCTOPUS_UV:-$(command -v uv || true)}"
[[ "$output" == /* && "$output" != / && ! -e "$output" && ! -L "$output" ]] || die 'output must be one absent absolute path'
[[ -n "$uv" && -x "$uv" ]] || die 'uv is required on the controlled build machine'
[[ -n "$adapters" && -d "$adapters" ]] || die 'OC_HOSTING_ADAPTERS must name the pre-fetched pinned adapters'

mkdir -p "$(dirname "$output")"
mkdir "$output"
mkdir -p "$root/.gen"
scratch="$(mktemp -d "$root/.gen/oc-hosting-native.XXXXXX")"
success=0
cleanup() {
  find "$scratch" -mindepth 1 -delete 2>/dev/null || true
  rmdir "$scratch" 2>/dev/null || true
  if [[ "$success" -ne 1 && -d "$output" && ! -L "$output" ]]; then
    find "$output" -mindepth 1 -delete 2>/dev/null || true
    rmdir "$output" 2>/dev/null || true
  fi
}
trap cleanup EXIT
for platform in windows-x86_64 macos-arm64 linux-x86_64 linux-arm64; do
  runtime="$scratch/$platform"
  "$python" deployment/official/hosting_bundle.py build \
    --output "$runtime" --platform "$platform" --source-revision "$revision" \
    --cache "$cache" --uv "$uv" --adapters "$adapters"
  "$python" deployment/official/hosting_bundle.py package \
    --runtime "$runtime" --output "$output"
done
"$python" deployment/official/hosting_release.py seal \
  --directory "$output" --source-revision "$revision" --private-key "$key"
"$python" deployment/official/hosting_release.py verify --directory "$output"
success=1
printf 'Built signed native hosting component %s from %s at %s\n' "$version" "$revision" "$output"

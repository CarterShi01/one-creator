#!/usr/bin/env bash
# Build and sign self-contained native OC Autopilot packages on the release machine.
set -Eeuo pipefail
umask 077

die() { printf 'OC Autopilot release: %s\n' "$*" >&2; exit 1; }
[[ "${CONTEXTOCTOPUS_BUILD_AUTOPILOT_RELEASE:-}" == YES ]] || \
  die 'set CONTEXTOCTOPUS_BUILD_AUTOPILOT_RELEASE=YES to build a signed release'

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "$here/../.." && pwd)"
cd "$root"
python="${CONTEXTOCTOPUS_BUILD_PYTHON:-/usr/bin/python3.12}"
key="${CONTEXTOCTOPUS_RELEASE_SIGNING_KEY:-/home/claude-user/.local/share/contextoctopus-release/signing/release-v1.pem}"
version="$($python -c 'import autopilot.oc_autopilot as p; print(p.__version__)')"

[[ -x "$python" && "$($python -c 'import sys; print(".".join(map(str, sys.version_info[:2])))')" == 3.12 ]] || die 'Python 3.12 is required'
[[ -f "$key" && ! -L "$key" ]] || die 'release signing key is unavailable'
[[ "$(git branch --show-current)" == master && -z "$(git status --porcelain)" ]] || die 'build requires a clean master'
revision="$(git rev-parse HEAD)"
output="${CONTEXTOCTOPUS_AUTOPILOT_OUTPUT_ROOT:-$root/dist/official/autopilot/$version-${revision:0:12}}"
cache="${CONTEXTOCTOPUS_NATIVE_CACHE:-$root/.gen/native-cache}"
uv="${CONTEXTOCTOPUS_UV:-$(command -v uv || true)}"
[[ "$output" == /* && "$output" != / && ! -e "$output" && ! -L "$output" ]] || die 'output must be one absent absolute path'
[[ -n "$uv" && -x "$uv" ]] || die 'uv is required on the controlled build machine'

mkdir -p "$(dirname "$output")"
mkdir "$output"
mkdir -p "$root/.gen"
scratch="$(mktemp -d "$root/.gen/oc-autopilot-native.XXXXXX")"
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
for platform in linux-x86_64 linux-arm64; do
  runtime="$scratch/$platform"
  "$python" deployment/official/autopilot_bundle.py build \
    --output "$runtime" --platform "$platform" --source-revision "$revision" \
    --cache "$cache" --uv "$uv"
  "$python" deployment/official/autopilot_bundle.py package \
    --runtime "$runtime" --output "$output"
done
"$python" deployment/official/autopilot_release.py seal \
  --directory "$output" --source-revision "$revision" --private-key "$key"
"$python" deployment/official/autopilot_release.py verify --directory "$output"
success=1
printf 'Built signed native OC Autopilot %s from %s at %s\n' "$version" "$revision" "$output"

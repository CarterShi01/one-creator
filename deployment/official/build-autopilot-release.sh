#!/usr/bin/env bash
# Build and sign the independent OC Autopilot package on the controlled release machine.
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
output="${CONTEXTOCTOPUS_AUTOPILOT_OUTPUT_ROOT:-$root/dist/official/autopilot/$version}"

[[ "$output" == /* && "$output" != / && ! -e "$output" && ! -L "$output" ]] || die 'output must be one absent absolute path'
[[ -x "$python" && "$($python -c 'import sys; print(".".join(map(str, sys.version_info[:2])))')" == 3.12 ]] || die 'Python 3.12 is required'
[[ -f "$key" && ! -L "$key" ]] || die 'release signing key is unavailable'
[[ "$(git branch --show-current)" == master && -z "$(git status --porcelain)" ]] || die 'build requires a clean master'
revision="$(git rev-parse HEAD)"

mkdir -p "$(dirname "$output")"
"$python" autopilot/packaging/build.py --out "$output"
"$python" deployment/official/autopilot_release.py seal \
  --directory "$output" --source-revision "$revision" --private-key "$key"
"$python" deployment/official/autopilot_release.py verify --directory "$output"
printf 'Built signed OC Autopilot %s from %s at %s\n' "$version" "$revision" "$output"

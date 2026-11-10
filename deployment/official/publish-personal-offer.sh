#!/usr/bin/env bash
# Turn one published runtime release into the official site's Linux entry.
#
#   deployment/official/publish-personal-offer.sh RECEIPT PUBLICATION_PACKAGE [OUTPUT_DIR]
#
# 1. downloads every published file through the private-preview gate, without redirects, and
#    compares it with the exact package that was sent to the release host;
# 2. writes OUTPUT_DIR/{install.sh,catalog.json,verification.json}, the input
#    of the official site build (OC_SERVER_DOWNLOAD_DIR);
# 3. prints the four values official Home needs to advertise the release.
#
# This script changes nothing on any remote host.  Building and deploying the
# site, and updating the official Home environment, are separate reviewed
# operator steps (see deployment/official/README.md).
set -Eeuo pipefail
umask 077

die() {
  printf 'OC release offer: %s\n' "$*" >&2
  exit 1
}

[[ "$#" == 2 || "$#" == 3 ]] || die 'usage: publish-personal-offer.sh RECEIPT PUBLICATION_PACKAGE [OUTPUT_DIR]'
receipt="$(realpath -- "$1")"
package="$(realpath -- "$2")"
repository_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
output="${3:-$repository_root/dist/official/server-entry}"
[[ "$output" == /* ]] || output="$PWD/$output"
official_origin="${CONTEXTOCTOPUS_OFFICIAL_ORIGIN:-https://oc.enjoyapier.cloud}"
python="${CONTEXTOCTOPUS_PYTHON:-$repository_root/.venv/bin/python}"

[[ -f "$receipt" && ! -L "$receipt" ]] || die 'receipt must be a regular file'
[[ -f "$package" && ! -L "$package" ]] || die 'publication package must be a regular file'
[[ ! -e "$output" && ! -L "$output" ]] || die 'output directory must not exist'
[[ -x "$python" ]] || die 'the locked project Python environment is unavailable'

verification="$(mktemp)"
trap 'rm -f -- "$verification"' EXIT

cookie_jar="${CONTEXTOCTOPUS_PREVIEW_COOKIE_JAR:-}"
[[ -n "$cookie_jar" ]] || die 'CONTEXTOCTOPUS_PREVIEW_COOKIE_JAR is required during private preview'
cookie_jar="$(realpath -- "$cookie_jar")"
[[ -f "$cookie_jar" && ! -L "$cookie_jar" ]] || die 'preview cookie jar must be a regular file'

# The verifier needs only the standard library and proves the public bytes.
"$python" "$repository_root/deployment/release_host.py" verify-publication \
  --receipt "$receipt" \
  --package "$package" \
  --public-base-url "$official_origin/releases" \
  --cookie-jar "$cookie_jar" > "$verification" || \
  die 'public release verification failed; nothing was written'

"$python" "$repository_root/deployment/native/release.py" website \
  --receipt "$receipt" \
  --verification "$verification" \
  --destination "$output" \
  --official-origin "$official_origin" >/dev/null || die 'the website entry could not be created'

"$python" - "$output/catalog.json" "$official_origin" <<'PY'
import json
import sys

catalog = json.load(open(sys.argv[1], encoding="utf-8"))
origin = sys.argv[2]
print(f"""
Verified {catalog['release_id']}.  Website entry: {sys.argv[1].rsplit('/', 1)[0]}

Next (operator steps, each reviewed separately):
  1. Build and deploy the official site with
       OC_SERVER_DOWNLOAD_DIR={sys.argv[1].rsplit('/', 1)[0]}
  2. Set these on official Home and restart it:
       OC_HOME_INSTALLER_URL={origin}/install.sh
       OC_HOME_INSTALLER_SHA256={catalog['bootstrap']['sha256']}
       OC_HOME_PERSONAL_RELEASE_URL={catalog['manifest']['url']}
       OC_HOME_PERSONAL_RELEASE_VERSION={catalog['version']}
  3. On a clean Linux server run:  {catalog['command']}
""")
PY

#!/usr/bin/env bash
# Send one retained publication package through the dedicated SSH forced command.
set -Eeuo pipefail
umask 077

die() {
  printf 'ContextOctopus release publication: %s\n' "$*" >&2
  exit 1
}

[[ "${CONTEXTOCTOPUS_PUBLISH_OFFICIAL_RELEASE:-}" == YES ]] || \
  die 'set CONTEXTOCTOPUS_PUBLISH_OFFICIAL_RELEASE=YES for this external mutation'

for name in RELEASE_PUBLISH_HOST RELEASE_PUBLISH_USER RELEASE_PUBLISH_KEY_PATH \
  RELEASE_PUBLISH_KNOWN_HOSTS_PATH RELEASE_PUBLICATION_PACKAGE_PATH RELEASE_PUBLICATION_RECEIPT_PATH; do
  [[ -n "${!name:-}" ]] || die "$name is required"
done

[[ "$RELEASE_PUBLISH_HOST" =~ ^[A-Za-z0-9][A-Za-z0-9.-]{0,252}$ ]] || \
  die 'RELEASE_PUBLISH_HOST must be one DNS name or IPv4 address'
[[ "$RELEASE_PUBLISH_USER" =~ ^[a-z_][a-z0-9_-]{0,31}$ ]] || \
  die 'RELEASE_PUBLISH_USER is invalid'
publish_port="${RELEASE_PUBLISH_PORT:-22}"
[[ "$publish_port" =~ ^[0-9]{1,5}$ ]] && (( publish_port >= 1 && publish_port <= 65535 )) || \
  die 'RELEASE_PUBLISH_PORT must be an integer from 1 through 65535'

for name in RELEASE_PUBLISH_KEY_PATH RELEASE_PUBLISH_KNOWN_HOSTS_PATH \
  RELEASE_PUBLICATION_PACKAGE_PATH RELEASE_PUBLICATION_RECEIPT_PATH; do
  [[ "${!name}" == /* && "${!name}" != / ]] || die "$name must be an absolute non-root path"
  [[ "${!name}" != *$'\n'* && "${!name}" != *$'\r'* ]] || die "$name contains a newline"
done

[[ -f "$RELEASE_PUBLISH_KEY_PATH" && ! -L "$RELEASE_PUBLISH_KEY_PATH" ]] || \
  die 'release publisher private key must be one real file'
[[ -f "$RELEASE_PUBLISH_KNOWN_HOSTS_PATH" && ! -L "$RELEASE_PUBLISH_KNOWN_HOSTS_PATH" ]] || \
  die 'release publisher known_hosts must be one real file'
[[ -f "$RELEASE_PUBLICATION_PACKAGE_PATH" && ! -L "$RELEASE_PUBLICATION_PACKAGE_PATH" ]] || \
  die 'publication package must be one real file'
[[ ! -e "$RELEASE_PUBLICATION_RECEIPT_PATH" && ! -L "$RELEASE_PUBLICATION_RECEIPT_PATH" ]] || \
  die 'publication receipt destination must be absent'
(( (8#$(stat -c %a "$RELEASE_PUBLISH_KEY_PATH") & 8#077) == 0 )) || \
  die 'release publisher private key must not grant group or other access'
known_host="$RELEASE_PUBLISH_HOST"
[[ "$publish_port" == 22 ]] || known_host="[$RELEASE_PUBLISH_HOST]:$publish_port"
ssh-keygen -F "$known_host" -f "$RELEASE_PUBLISH_KNOWN_HOSTS_PATH" >/dev/null || \
  die 'known_hosts does not pin RELEASE_PUBLISH_HOST'

script_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
temporary_receipt="$(mktemp \
  "$(dirname "$RELEASE_PUBLICATION_RECEIPT_PATH")/.contextoctopus-release-receipt.XXXXXX")"
chmod 0600 "$temporary_receipt"
cleanup() {
  rm -f -- "$temporary_receipt"
}
trap cleanup EXIT

unset SSH_AUTH_SOCK
ssh -F /dev/null -T \
  -p "$publish_port" \
  -o BatchMode=yes \
  -o PasswordAuthentication=no \
  -o KbdInteractiveAuthentication=no \
  -o PreferredAuthentications=publickey \
  -o IdentitiesOnly=yes \
  -o StrictHostKeyChecking=yes \
  -o "UserKnownHostsFile=$RELEASE_PUBLISH_KNOWN_HOSTS_PATH" \
  -o ClearAllForwardings=yes \
  -o ConnectTimeout=15 \
  -o ServerAliveInterval=15 \
  -o ServerAliveCountMax=2 \
  -o RequestTTY=no \
  -o LogLevel=ERROR \
  -i "$RELEASE_PUBLISH_KEY_PATH" \
  -- "$RELEASE_PUBLISH_USER@$RELEASE_PUBLISH_HOST" publish-personal-release \
  < "$RELEASE_PUBLICATION_PACKAGE_PATH" > "$temporary_receipt"

python3 "$script_root/release_host.py" verify-receipt \
  --receipt "$temporary_receipt" \
  --package "$RELEASE_PUBLICATION_PACKAGE_PATH" \
  --public-base-url https://oc.enjoyapier.cloud/releases >/dev/null
ln -- "$temporary_receipt" "$RELEASE_PUBLICATION_RECEIPT_PATH"
rm -f -- "$temporary_receipt"
chmod 0600 "$RELEASE_PUBLICATION_RECEIPT_PATH"

if [[ -n "${GITHUB_OUTPUT:-}" ]]; then
  python3 - "$RELEASE_PUBLICATION_RECEIPT_PATH" "$GITHUB_OUTPUT" <<'PY'
import json
import sys
from pathlib import Path

receipt = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
with Path(sys.argv[2]).open("a", encoding="utf-8") as output:
    for key in (
        "status", "version", "publication_url", "installer_url",
        "installer_sha256", "release_url", "release_sha256",
    ):
        value = receipt[key]
        if not isinstance(value, str) or "\n" in value or "\r" in value:
            raise SystemExit(f"unsafe receipt output: {key}")
        output.write(f"{key}={value}\n")
PY
fi

printf 'Official release publication verified: %s\n' "$RELEASE_PUBLICATION_RECEIPT_PATH"

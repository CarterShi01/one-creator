#!/usr/bin/env bash
# Install one already-uploaded, checksum-closed website candidate. Production
# execution is intentionally fixed to the isolated staging root.
set -euo pipefail

ROOT="${OC_STAGING_REMOTE_ROOT:-/var/www/contextoctopus-staging}"
TEST_MODE="${OC_STAGING_REMOTE_TEST_MODE:-}"
CANDIDATE_ID="${CANDIDATE_ID:?CANDIDATE_ID is required}"
REMOTE_STAGE="${REMOTE_STAGE:?REMOTE_STAGE is required}"

if [[ "$ROOT" != "/var/www/contextoctopus-staging" ]]; then
  [[ "$TEST_MODE" == "1" && "$ROOT" =~ ^/tmp/oc-staging-remote-test-[A-Za-z0-9._-]+$ ]] || {
    echo "remote installer refuses a non-staging root" >&2
    exit 2
  }
fi
[[ "$CANDIDATE_ID" =~ ^[A-Za-z0-9._-]+$ ]] || { echo "unsafe candidate ID" >&2; exit 2; }
if [[ "$TEST_MODE" == "1" ]]; then
  [[ "$REMOTE_STAGE" == "$ROOT"/upload ]] || { echo "unsafe test upload path" >&2; exit 2; }
else
  [[ "$REMOTE_STAGE" =~ ^/home/deploy/contextoctopus-staging-upload\.[A-Za-z0-9]+$ ]] || {
    echo "unsafe staging upload path" >&2
    exit 2
  }
fi

for command in find flock readlink sha256sum; do
  command -v "$command" >/dev/null 2>&1 || { echo "$command is required" >&2; exit 2; }
done

RELEASE="$ROOT/releases/$CANDIDATE_ID"
RECEIPT="$ROOT/receipts/$CANDIDATE_ID.json"
INCOMING="$ROOT/releases/.incoming-$CANDIDATE_ID"
INCOMING_RECEIPT="$ROOT/receipts/.incoming-$CANDIDATE_ID.json"
CURRENT_LINK="$ROOT/.current-$CANDIDATE_ID"
payload_owned=0
receipt_owned=0

rollback_incomplete() {
  current_target="$(readlink "$ROOT/current" 2>/dev/null || true)"
  if [[ "$current_target" != "releases/$CANDIDATE_ID" ]]; then
    if [[ "$payload_owned" -eq 1 ]]; then
      for directory in "$INCOMING" "$RELEASE"; do
        if [[ -d "$directory" ]]; then
          find "$directory" -mindepth 1 -delete
          rmdir "$directory"
        fi
      done
    fi
    if [[ "$receipt_owned" -eq 1 ]]; then
      rm -f "$INCOMING_RECEIPT" "$RECEIPT"
    fi
  fi
  rm -f "$CURRENT_LINK"
}

test -d "$ROOT" && test ! -L "$ROOT"
test -d "$ROOT/releases" && test ! -L "$ROOT/releases" && test -w "$ROOT/releases"
test -d "$ROOT/receipts" && test ! -L "$ROOT/receipts" && test -w "$ROOT/receipts"
test -d "$REMOTE_STAGE" && test ! -L "$REMOTE_STAGE"
exec 9>"$ROOT/.publish.lock"
flock -n 9
trap rollback_incomplete EXIT

test ! -e "$RELEASE" && test ! -e "$RECEIPT"
test ! -e "$INCOMING" && test ! -e "$INCOMING_RECEIPT" && test ! -e "$CURRENT_LINK"
if [[ -e "$ROOT/current" || -L "$ROOT/current" ]]; then
  test -L "$ROOT/current"
  current_target="$(readlink "$ROOT/current")"
  [[ "$current_target" =~ ^releases/[A-Za-z0-9._-]+$ ]]
  [[ "$current_target" != "releases/$CANDIDATE_ID" ]]
fi
test -f "$REMOTE_STAGE/index.html"
test -f "$REMOTE_STAGE/downloads/catalog.json"
test -s "$REMOTE_STAGE/.oc-publication.json"
test -s "$REMOTE_STAGE/.oc-dist.sha256"
test -z "$(find "$REMOTE_STAGE" -type l -print -quit)"
test -z "$(find "$REMOTE_STAGE" ! -type d ! -type f -print -quit)"
test -z "$(find "$REMOTE_STAGE" -type f -links +1 -print -quit)"
expected_files="$(wc -l < "$REMOTE_STAGE/.oc-dist.sha256")"
actual_files="$(find "$REMOTE_STAGE" -type f ! -name .oc-publication.json ! -name .oc-dist.sha256 | wc -l)"
test "$actual_files" -eq "$expected_files"
(
  cd "$REMOTE_STAGE"
  sha256sum --strict -c .oc-dist.sha256 >/dev/null
)

install -d -m 0755 "$INCOMING"
payload_owned=1
cp -a "$REMOTE_STAGE"/. "$INCOMING"/
rm "$INCOMING/.oc-publication.json" "$INCOMING/.oc-dist.sha256"
find "$INCOMING" -type d -exec chmod 0755 {} +
find "$INCOMING" -type f -exec chmod 0644 {} +
install -m 0600 "$REMOTE_STAGE/.oc-publication.json" "$INCOMING_RECEIPT"
receipt_owned=1
(
  cd "$INCOMING"
  sha256sum --strict -c "$REMOTE_STAGE/.oc-dist.sha256" >/dev/null
)
mv -T "$INCOMING" "$RELEASE"
mv -T "$INCOMING_RECEIPT" "$RECEIPT"
test -f "$RELEASE/index.html"
test -f "$RELEASE/downloads/catalog.json"
(
  cd "$RELEASE"
  sha256sum --strict -c "$REMOTE_STAGE/.oc-dist.sha256" >/dev/null
)
ln -s "releases/$CANDIDATE_ID" "$CURRENT_LINK"
test -f "$CURRENT_LINK/index.html"
test -f "$CURRENT_LINK/downloads/catalog.json"
mv -Tf "$CURRENT_LINK" "$ROOT/current"
trap - EXIT

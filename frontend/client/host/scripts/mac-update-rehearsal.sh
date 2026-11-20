#!/bin/sh
# Rehearse one macOS in-app update on a test Mac, without the official website.
#
# The client only updates from the signed release manifest, so a build made on
# a test machine cannot be offered to it. This runs the same script the client
# runs (mac-apply-update.sh, taken from the installed application) against a
# zip you built, and prints the receipt. It is a tool for the acceptance run in
# docs/runbooks/oc-desktop-mac-acceptance.md; it is not shipped in the package
# and checks no release signature, so never use it to distribute anything.
#
#   mac-update-rehearsal.sh <OC-x.y.z-mac-arch.zip> [--inject-failure] [--team-id TEAMID]
#                           [--app /Applications/OC.app] [--state-root ~/.oc/product]
#
# Quit OC first. Exit status is the update script's: 0 accepted, 2 rolled back, 1 failed.

set -u
PATH=/usr/bin:/bin:/usr/sbin:/sbin
export PATH

archive="" app="/Applications/OC.app" state_root="$HOME/.oc/product" team_id="" inject=0

while [ $# -gt 0 ]; do
  case "$1" in
    --inject-failure) inject=1; shift ;;
    --team-id) team_id=$2; shift 2 ;;
    --app) app=$2; shift 2 ;;
    --state-root) state_root=$2; shift 2 ;;
    -*) echo "Unknown option: $1" >&2; exit 64 ;;
    *) [ -z "$archive" ] || { echo "Give one archive." >&2; exit 64; }; archive=$1; shift ;;
  esac
done

fail() { echo "mac-update-rehearsal: $1" >&2; exit 64; }

[ "$(uname -s)" = "Darwin" ] || fail "this rehearsal runs on macOS only"
[ -n "$archive" ] && [ -f "$archive" ] || fail "give the zip built by 'npm run dist' (OC-<version>-mac-<arch>.zip)"
case "$archive" in /*) ;; *) archive="$PWD/$archive" ;; esac
[ -d "$app" ] && [ -f "$app/Contents/MacOS/OC" ] || fail "no installed application at $app"
script="$app/Contents/Resources/updates/mac-apply-update.sh"
[ -f "$script" ] || fail "the installed application carries no update script; it predates in-app update on macOS"
# An OC that was opened but never set up has no state directory yet; the client
# creates it before it starts an update, and so does this.
[ -d "$state_root" ] || mkdir -p -m 700 "$state_root" || fail "cannot create the OC state directory $state_root"

expected=$(basename "$archive" | sed -n 's/^OC-\([0-9][0-9]*\.[0-9][0-9]*\.[0-9][0-9]*\)-mac-[a-z0-9]*\.zip$/\1/p')
[ -n "$expected" ] || fail "the archive must be named OC-<x.y.z>-mac-<arch>.zip"
current=$(plutil -extract CFBundleShortVersionString raw -o - "$app/Contents/Info.plist") || fail "cannot read the installed version"
python="$app/Contents/Resources/runtime/python/bin/python3"
release=$("$python" -I -c 'import json,sys; print(json.load(open(sys.argv[1]))["release_id"])' \
  "$app/Contents/Resources/runtime/runtime.json") || fail "cannot read the installed runtime release"
if ps -axo comm= | grep -Fq "$app/Contents/MacOS/OC"; then fail "OC is running; quit it first"; fi

profile="$HOME/Library/Application Support/OC"
[ -d "$profile" ] || fail "no OC profile at $profile; open OC once first"
transaction="$profile/updates/transactions/rehearsal-$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$transaction" || fail "cannot create $transaction"
# The client runs a copy from outside the application it is about to replace; so does this.
cp "$script" "$transaction/apply-update.sh" || fail "cannot copy the update script"

echo "Rehearsing $current -> $expected on $app"
echo "Transaction: $transaction"

set -- --archive "$archive" --sha256 "$(shasum -a 256 "$archive" | awk '{ print $1 }')" \
  --expected-version "$expected" --rollback-version "$current" --rollback-release "$release" \
  --app "$app" --state-root "$state_root" --profile "$profile" \
  --parent-pid 99999999 --receipt "$transaction/receipt.json" --transaction "$transaction"
if [ -n "$team_id" ]; then set -- "$@" --team-id "$team_id"; else set -- "$@" --allow-unsigned; fi
[ "$state_root" = "$HOME/.oc/product" ] || set -- "$@" --custom-state-root
[ "$inject" = "0" ] || set -- "$@" --inject-post-install-health-failure

# Printed so that one argument can be changed by hand for the refusal cases of the runbook.
printf 'Command: /bin/sh "%s"' "$transaction/apply-update.sh"
for argument in "$@"; do printf ' "%s"' "$argument"; done
printf '\n'

/bin/sh "$transaction/apply-update.sh" "$@"
status=$?
echo "Exit status: $status (0 accepted, 2 rolled back, 1 failed)"
echo "--- receipt"
cat "$transaction/receipt.json" 2>/dev/null || echo "(no receipt was written)"
echo "--- last lines of the log"
tail -n 20 "$transaction/apply.log" 2>/dev/null
exit "$status"

#!/bin/sh
# Apply one verified OC update on macOS, and put the previous application back
# if the new one is not healthy.
#
# The client starts this script detached and then quits. The script waits for
# it to exit, checks the downloaded archive once more, swaps the application
# bundle, checks that the new application and the data it must keep are intact,
# and opens it again. The application that was installed is moved aside, never
# deleted, until the new one has passed; any failure after the swap moves it
# back. Nothing here removes a quarantine attribute, changes a Gatekeeper
# setting or asks for administrator rights.
#
# Exit status: 0 accepted, 2 rolled back, 1 failed (see the receipt).
#
# --tool-root replaces the system tools with stand-ins from one directory. It
# exists for tests on other systems; the client never passes it, and a receipt
# written with it is marked so the client will not show it.

PATH=/usr/bin:/bin:/usr/sbin:/sbin
export PATH
umask 077

archive="" sha256="" expected_version="" rollback_version="" rollback_release=""
app="" state_root="" profile="" parent_pid="" receipt="" transaction=""
team_id="" tool_root="" allow_unsigned=0 inject_failure=0 custom_state_root=0

while [ $# -gt 0 ]; do
  case "$1" in
    --archive) archive=$2; shift 2 ;;
    --sha256) sha256=$2; shift 2 ;;
    --expected-version) expected_version=$2; shift 2 ;;
    --rollback-version) rollback_version=$2; shift 2 ;;
    --rollback-release) rollback_release=$2; shift 2 ;;
    --app) app=$2; shift 2 ;;
    --state-root) state_root=$2; shift 2 ;;
    --profile) profile=$2; shift 2 ;;
    --parent-pid) parent_pid=$2; shift 2 ;;
    --receipt) receipt=$2; shift 2 ;;
    --transaction) transaction=$2; shift 2 ;;
    --team-id) team_id=$2; shift 2 ;;
    --tool-root) tool_root=$2; shift 2 ;;
    --allow-unsigned) allow_unsigned=1; shift ;;
    --custom-state-root) custom_state_root=1; shift ;;
    --inject-post-install-health-failure) inject_failure=1; shift ;;
    *) echo "Unknown option: $1" >&2; exit 64 ;;
  esac
done

# ---- arguments ---------------------------------------------------------------

usage() { echo "mac-apply-update: $1" >&2; exit 64; }

# An absolute path without characters that would need escaping in JSON or in
# the pattern that finds this application's processes.
plain_path() {
  case "$1" in /*) ;; *) return 1 ;; esac
  case "$1" in *'"'*|*'\'*) return 1 ;; esac
  [ "$(printf '%s' "$1" | wc -l | tr -d ' ')" = "0" ] || return 1
  [ "$1" != "/" ] && [ "$1" != "$HOME" ] && [ "$1" != "$HOME/" ]
}

for value in "$archive" "$app" "$state_root" "$profile" "$receipt" "$transaction"; do
  plain_path "$value" || usage "every path must be absolute, plain and narrower than the home directory"
done
[ -z "$tool_root" ] || plain_path "$tool_root" || usage "invalid tool root"
printf '%s' "$sha256" | grep -Eq '^[a-f0-9]{64}$' || usage "invalid SHA-256"
for value in "$expected_version" "$rollback_version"; do
  printf '%s' "$value" | grep -Eq '^[0-9]+\.[0-9]+\.[0-9]+$' || usage "invalid version"
done
printf '%s' "$rollback_release" | grep -Eq '^[0-9A-Za-z][0-9A-Za-z.-]{2,119}$' || usage "invalid runtime release"
printf '%s' "$parent_pid" | grep -Eq '^[1-9][0-9]{0,9}$' || usage "invalid parent process"
if [ "$allow_unsigned" = "0" ]; then
  printf '%s' "$team_id" | grep -Eq '^[A-Z0-9]{10}$' || usage "a signed update needs the expected team"
fi
case "$app" in *.app) ;; *) usage "the application must be an .app bundle" ;; esac
[ -d "$app" ] && [ ! -L "$app" ] && [ -f "$app/Contents/MacOS/OC" ] || usage "the installed application is not where it was said to be"
[ -d "$transaction" ] && [ ! -L "$transaction" ] && [ -O "$transaction" ] || usage "the transaction directory must already exist and be ours"
[ ! -L "$receipt" ] || usage "the receipt must not be a link"
# Everything above is a property of the arguments, which the client checked
# before it quit. What follows can also fail because of the state of this Mac;
# from here on a refusal is written down and OC is opened again, because by now
# nobody is looking at a terminal.

exec >>"$transaction/apply.log" 2>&1
echo "== $(date -u +%Y-%m-%dT%H:%M:%SZ) update $rollback_version -> $expected_version"

tool() {
  if [ -n "$tool_root" ]; then printf '%s/%s' "$tool_root" "$1"; return; fi
  case "$1" in
    spctl) printf '/usr/sbin/spctl' ;;
    ps) printf '/bin/ps' ;;
    *) printf '/usr/bin/%s' "$1" ;;
  esac
}
DITTO=$(tool ditto) CODESIGN=$(tool codesign) SPCTL=$(tool spctl) PLUTIL=$(tool plutil)
SHASUM=$(tool shasum) OPEN=$(tool open) CURL=$(tool curl) PS=$(tool ps) STAT=$(tool stat)

candidate_dir="$transaction/candidate"
candidate_app="$candidate_dir/OC.app"
rollback_dir="$transaction/rollback"
rollback_app="$rollback_dir/OC.app"
failed_dir="$transaction/failed"
probe="$transaction/probe.py"
before="$transaction/before.json"

failure=""
status="started"
candidate_signature="unknown"
rollback_signature="unknown"
candidate_release=""
health="null"
preserved="null"

fail() { failure=$1; echo "FAILED: $1"; return 1; }

# Open OC again, on the data directory it was using.
reopen() {
  if [ "$custom_state_root" = "1" ]; then "$OPEN" -n "$app" --args "$1" "--oc-state-root=$state_root"
  else "$OPEN" -n "$app" --args "$1"
  fi
}

# Stop before anything was looked at or changed: say why, and open OC again.
refuse() {
  failure=$1
  status="failed"
  echo "REFUSED: $1"
  write_receipt
  reopen --update-failed
  exit 1
}

# OC must be gone before it can be replaced, or opened again: a second copy
# started while the first is still quitting would simply give way to it.
wait_for_parent() {
  remaining=240
  while kill -0 "$parent_pid" 2>/dev/null; do
    [ "$remaining" -gt 0 ] || return 1
    sleep 0.25 2>/dev/null || sleep 1
    remaining=$((remaining - 1))
  done
}

# ---- receipt -----------------------------------------------------------------

json_text() { printf '%s' "$1" | tr -d '\000-\037' | sed 's/\\/\\\\/g; s/"/\\"/g' | cut -c1-2000; }
json_or_null() { if [ -n "$1" ]; then printf '"%s"' "$(json_text "$1")"; else printf 'null'; fi; }

write_receipt() {
  receipt_dir=$(dirname "$receipt")
  [ -d "$receipt_dir" ] || mkdir -p "$receipt_dir" || return 1
  partial="$receipt.partial-$$"
  {
    printf '{\n'
    printf '  "schema": "oc.mac-client-update/1",\n'
    [ -z "$tool_root" ] || printf '  "simulated": true,\n'
    printf '  "observed_at": "%s",\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    printf '  "status": "%s",\n' "$status"
    printf '  "candidate": {"filename": "%s", "sha256": "%s", "app_version": "%s", "runtime_release": %s, "signature": "%s"},\n' \
      "$(json_text "$(basename "$archive")")" "$sha256" "$expected_version" "$(json_or_null "$candidate_release")" "$(json_text "$candidate_signature")"
    printf '  "rollback": {"app_version": "%s", "runtime_release": "%s", "signature": "%s"},\n' \
      "$rollback_version" "$rollback_release" "$(json_text "$rollback_signature")"
    printf '  "preserved": %s,\n' "$preserved"
    printf '  "health": %s,\n' "$health"
    printf '  "failure": %s\n' "$(json_or_null "$failure")"
    printf '}\n'
  } >"$partial" && mv -f "$partial" "$receipt"
}

# ---- the helper that reads what the shell should not parse ---------------------

cat >"$probe" <<'PROBE'
import hashlib
import json
import sqlite3
import sys
from pathlib import Path

DURABLE_TABLES = (
    "area", "focus", "goal", "message", "notification_subscription",
    "oc_account_identity", "oc_account_user", "oc_scope_membership", "oc_team_authority",
    "oc_team_record", "oc_tenant", "project", "project_member", "record",
    "work_board", "work_task", "work_task_comment", "work_task_dependency",
)


def digest(path):
    path = Path(path)
    if not path.is_file():
        return None
    value = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def database(state_root):
    path = Path(state_root) / "instance" / "data" / "oc" / "state" / "oc.db"
    if not path.is_file():
        return {"bytes": 0, "quick_check": "missing", "durable_counts": {}}
    connection = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        known = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        counts = {}
        for name in DURABLE_TABLES:
            if name in known:
                quoted = '"' + name.replace('"', '""') + '"'
                counts[name] = connection.execute(f"SELECT COUNT(*) FROM {quoted}").fetchone()[0]
        return {
            "bytes": path.stat().st_size,
            "quick_check": connection.execute("PRAGMA quick_check").fetchone()[0],
            "durable_counts": counts,
        }
    finally:
        connection.close()


def fingerprint(state_root, profile):
    native = Path(state_root) / "instance" / "config" / "native.json"
    placement = json.loads(native.read_text(encoding="utf-8")) if native.is_file() else {}
    return {
        "instance_id": placement.get("instance_id"),
        "created_at": placement.get("created_at"),
        "native_config_sha256": digest(native),
        "database": database(state_root),
        "install_id_sha256": digest(Path(profile) / "oc-install-id"),
        "device_sessions_sha256": digest(Path(profile) / "oc-device-sessions.json"),
    }


def preserved(before_file, state_root, profile):
    expected = json.loads(Path(before_file).read_text(encoding="utf-8"))
    actual = fingerprint(state_root, profile)
    checks = {name: actual[name] == expected[name] for name in (
        "instance_id", "created_at", "native_config_sha256", "install_id_sha256", "device_sessions_sha256")}
    # A client that only connects to an OC elsewhere has no database here.
    had_database = expected["database"]["bytes"] > 0
    checks["database_exists"] = actual["database"]["bytes"] > 0 or not had_database
    checks["database_integrity"] = actual["database"]["quick_check"] == "ok" or (
        not had_database and actual["database"]["quick_check"] == "missing")
    regressions = sorted(
        name for name, count in expected["database"]["durable_counts"].items()
        if actual["database"]["durable_counts"].get(name, -1) < count)
    checks["database_durable_rows"] = not regressions
    result = {
        "ok": all(checks.values()),
        "checks": checks,
        "database": {
            "before_bytes": expected["database"]["bytes"],
            "after_bytes": actual["database"]["bytes"],
            "durable_regressions": regressions,
        },
    }
    print(json.dumps(result, sort_keys=True))
    return 0 if result["ok"] else 3


def main(argv):
    mode = argv[1]
    if mode == "fingerprint":
        print(json.dumps(fingerprint(argv[2], argv[3]), sort_keys=True))
        return 0
    if mode == "preserved":
        return preserved(argv[2], argv[3], argv[4])
    if mode == "request":
        print(json.dumps({"action": argv[2], "input": {}, "stateRoot": argv[3]}))
        return 0
    if mode == "runtime-result":
        response = json.load(sys.stdin)
        if response.get("ok") is not True or not isinstance(response.get("result"), dict):
            return 3
        result = response["result"].get("state") or response["result"]
        mode_value = result.get("mode")
        if mode_value not in (None, "create", "join"):
            return 3
        print(mode_value or "none", result.get("phase") or "unknown")
        return 0
    if mode == "runtime-manifest":
        manifest = json.loads(Path(argv[2]).read_text(encoding="utf-8"))
        release = manifest.get("release_id")
        import re
        if manifest.get("schema") != "contextoctopus.native-bundle/1" or not isinstance(release, str) \
                or not re.fullmatch(r"[0-9A-Za-z][0-9A-Za-z.-]{2,119}", release):
            return 3
        print(release)
        return 0
    if mode == "server-info":
        info = json.load(sys.stdin)
        if info.get("schema") != "oc.server-info/1" or info.get("api_contract") != 1:
            return 3
        return 0
    if mode == "health":
        version, release, signature, runtime_mode, phase, served = argv[2:8]
        print(json.dumps({
            "ok": True, "app_version": version, "runtime_release": release, "signature": signature,
            "mode": None if runtime_mode == "none" else runtime_mode, "phase": phase,
            "server_schema": "oc.server-info/1" if served == "1" else None,
            "api_contract": 1 if served == "1" else None,
        }, sort_keys=True))
        return 0
    return 64


sys.exit(main(sys.argv))
PROBE

# ---- the installed application -----------------------------------------------

runtime_of() { printf '%s/Contents/Resources/runtime' "$1"; }
python_of() { printf '%s/python/bin/python3' "$(runtime_of "$1")"; }

probe_with() { bundle=$1; shift; "$(python_of "$bundle")" -I "$probe" "$@"; }

# Ask the facade of one application bundle to do one thing; prints "<mode> <phase>".
runtime_call() {
  bundle=$1 action=$2
  runtime=$(runtime_of "$bundle")
  request=$(probe_with "$bundle" request "$action" "$state_root") || return 1
  response=$(
    cd "$runtime" || exit 1
    unset PYTHONHOME PYTHONSTARTUP PYTHONUSERBASE PYTHONSAFEPATH PYTHONEXECUTABLE PYTHONINSPECT VIRTUAL_ENV CONDA_PREFIX
    PYTHONPATH="$runtime/facade:$runtime/product:$runtime/envs/core" PYTHONNOUSERSITE=1 \
    PYTHONDONTWRITEBYTECODE=1 PYTHONUTF8=1 OC_NATIVE_RUNTIME="$runtime" \
      sh -c 'printf "%s" "$1" | "$2" -s -m desktop.runtime' sh "$request" "$(python_of "$bundle")"
  ) || return 1
  printf '%s' "$response" | probe_with "$bundle" runtime-result
}

bundle_version() { "$PLUTIL" -extract CFBundleShortVersionString raw -o - "$1/Contents/Info.plist"; }

# NotSigned, AdHoc, DeveloperID:<team>, Rejected or Invalid.
# An ad-hoc signature names nobody, so whether its seal verifies proves nothing:
# for such a build the signed release manifest's SHA-256 is the integrity check.
signature_state() {
  details=$("$CODESIGN" -dv --verbose=4 "$1" 2>&1)
  if [ $? -ne 0 ]; then
    case "$details" in *"not signed at all"*) echo NotSigned ;; *) echo Invalid ;; esac
    return
  fi
  if printf '%s\n' "$details" | grep -q '^Signature=adhoc$'; then echo AdHoc; return; fi
  team=$(printf '%s\n' "$details" | sed -n 's/^TeamIdentifier=\([A-Z0-9]\{10\}\)$/\1/p' | head -n 1)
  if [ -z "$team" ] || ! printf '%s\n' "$details" | grep -q '^Authority=Developer ID Application:'; then
    echo Invalid; return
  fi
  if ! "$CODESIGN" --verify --deep --strict "$1" >/dev/null 2>&1; then echo Invalid; return; fi
  if ! "$SPCTL" --assess --type execute "$1" >/dev/null 2>&1; then echo Rejected; return; fi
  echo "DeveloperID:$team"
}

signature_allowed() {
  if [ "$allow_unsigned" = "1" ]; then
    [ "$1" = "NotSigned" ] || [ "$1" = "AdHoc" ]
  else
    [ "$1" = "DeveloperID:$team_id" ]
  fi
}

bundle_processes() {
  # Only a process whose executable path starts with this bundle: another copy of
  # OC somewhere else on the disk is not ours to wait for or to stop.
  "$PS" -axo pid=,comm= | awk -v prefix="$app/Contents/" '{
    pid = $1; path = $0; sub(/^[ \t]*[0-9]+[ \t]+/, "", path)
    if (index(path, prefix) == 1) print pid
  }'
}

wait_for_processes() {
  remaining=$1
  while [ "$remaining" -gt 0 ]; do
    [ -n "$(bundle_processes)" ] || return 0
    sleep 1
    remaining=$((remaining - 1))
  done
  return 1
}

stop_installed() {
  if [ -x "$(python_of "$app")" ]; then
    state=$(runtime_call "$app" status) || { [ "$1" = "required" ] && return 1; state="none unknown"; }
    case "$state" in create\ *)
      runtime_call "$app" stop >/dev/null || { [ "$1" = "required" ] && return 1; } ;;
    esac
  elif [ "$1" = "required" ]; then return 1
  fi
  wait_for_processes 30 && return 0
  for pid in $(bundle_processes); do kill "$pid" 2>/dev/null; done
  wait_for_processes 15
}

# Version, signature, runtime identity and a live status; a local OC is started,
# asked for its contract and stopped again. Sets $health and $checked_release.
# A new application must carry the signature its release channel requires; the
# previous one, when it is put back, must carry the signature it had.
assert_installed() {
  want_version=$1 want_release=$2 enforce_signature=$3
  actual_version=$(bundle_version "$app") || return 1
  [ "$actual_version" = "$want_version" ] || { echo "installed version is $actual_version"; return 1; }
  signature=$(signature_state "$app")
  if [ "$enforce_signature" = "1" ]; then signature_allowed "$signature" || { echo "installed signature is $signature"; return 1; }
  else [ "$signature" = "$rollback_signature" ] || { echo "restored signature is $signature"; return 1; }
  fi
  checked_release=$(probe_with "$app" runtime-manifest "$(runtime_of "$app")/runtime.json") || return 1
  [ -z "$want_release" ] || [ "$checked_release" = "$want_release" ] || { echo "runtime release is $checked_release"; return 1; }
  state=$(runtime_call "$app" status) || return 1
  served=0
  case "$state" in create\ *)
    state=$(runtime_call "$app" start) || return 1
    case "$state" in *\ ready|*\ authorization-required) ;; *) echo "local OC is $state"; return 1 ;; esac
    "$CURL" -fsS --max-time 15 http://127.0.0.1:8787/v1/server-info | probe_with "$app" server-info || return 1
    served=1
    runtime_call "$app" stop >/dev/null || return 1 ;;
  esac
  health=$(probe_with "$app" health "$actual_version" "$checked_release" "$signature" "${state% *}" "${state#* }" "$served") || return 1
}

assert_preserved() {
  preserved=$(probe_with "$app" preserved "$before" "$state_root" "$profile")
  result=$?
  [ -n "$preserved" ] || preserved="null"
  return $result
}

resume_installed() {
  state=$(runtime_call "$app" status) || state="none unknown"
  case "$state" in create\ *) runtime_call "$app" start >/dev/null ;; esac
  reopen "$1"
}

# ---- before anything is changed -----------------------------------------------

prepare() {
  actual=$("$SHASUM" -a 256 "$archive" | awk '{ print $1 }')
  [ "$actual" = "$sha256" ] || { fail "The update archive differs from its approved SHA-256."; return 1; }

  rollback_signature=$(signature_state "$app")
  case "$rollback_signature" in Invalid|Rejected) fail "The installed application has a broken signature ($rollback_signature)."; return 1 ;; esac

  rm -rf "$candidate_dir" "$rollback_dir" "$failed_dir"
  mkdir "$candidate_dir" "$rollback_dir" "$failed_dir" || { fail "The transaction directory could not be prepared."; return 1; }
  "$DITTO" -x -k "$archive" "$candidate_dir" || { fail "The update archive could not be unpacked."; return 1; }
  [ -d "$candidate_app" ] && [ ! -L "$candidate_app" ] && [ -f "$candidate_app/Contents/MacOS/OC" ] \
    && [ "$(ls -A "$candidate_dir" | wc -l | tr -d ' ')" = "1" ] \
    || { fail "The update archive does not contain exactly one OC application."; return 1; }
  version=$(bundle_version "$candidate_app") || { fail "The new application does not state its version."; return 1; }
  [ "$version" = "$expected_version" ] || { fail "The new application is version $version, not $expected_version."; return 1; }
  candidate_signature=$(signature_state "$candidate_app")
  signature_allowed "$candidate_signature" || { fail "The new application's signature is $candidate_signature."; return 1; }

  stop_installed required || { fail "The installed OC could not be stopped safely."; return 1; }
  probe_with "$app" fingerprint "$state_root" "$profile" >"$before" || { fail "The data that must be kept could not be recorded."; return 1; }
}

# ---- the swap, and the way back -----------------------------------------------

install_candidate() {
  mv "$candidate_app" "$app" || { fail "The new application could not be put in place."; return 1; }
  assert_installed "$expected_version" "" 1 || { fail "The new application did not pass its health check."; return 1; }
  candidate_release=$checked_release
  [ "$inject_failure" = "0" ] || { fail "Injected client update post-install health failure."; return 1; }
  assert_preserved || { fail "OC identity, database or device-session preservation check failed."; return 1; }
}

restore_previous() {
  [ -d "$rollback_app" ] || return 1
  if [ -e "$app" ]; then
    stop_installed best-effort
    mv "$app" "$failed_dir/OC.app" || return 1
  fi
  mv "$rollback_app" "$app" || return 1
  assert_installed "$rollback_version" "$rollback_release" 0 || return 1
  assert_preserved
}

# Logging out or shutting down ends this script too. Once the installed
# application has been moved aside, being interrupted must not leave the Mac
# without OC: put the previous application back before going.
swapped=0
interrupted() {
  trap '' TERM INT HUP
  echo "Interrupted."
  if [ "$status" != "started" ]; then
    # The outcome was already decided; make sure it is the one on record.
    write_receipt
    exit 1
  fi
  failure="The update was interrupted before it finished."
  # No health check here: the system is taking processes down. The receipt
  # says so by carrying no health and no preservation result.
  health="null"
  preserved="null"
  if [ "$swapped" != "1" ]; then
    status="failed"
  elif [ -d "$rollback_app" ]; then
    # The previous application is still aside: whatever stands in its place is the unfinished one.
    if [ -e "$app" ] && ! mv "$app" "$failed_dir/OC.app"; then status="rollback-failed"
    elif mv "$rollback_app" "$app"; then status="interrupted"
    else status="rollback-failed"
    fi
  elif [ -d "$app" ] && [ -d "$candidate_app" ]; then
    # Nothing had been moved yet.
    status="failed"
  elif [ -d "$app" ]; then
    # It was already moved back when the interruption came; leave it where it is.
    status="interrupted"
  else
    status="rollback-failed"
  fi
  write_receipt
  exit 1
}
trap interrupted TERM INT HUP

if ! wait_for_parent; then
  # OC is still running, so there is nothing to open again.
  failure="OC did not exit before the update deadline."
  status="failed"
  echo "FAILED: $failure"
  write_receipt
  exit 1
fi
[ -f "$archive" ] && [ ! -L "$archive" ] || refuse "The update archive is missing or is not one regular file."
[ -d "$state_root" ] && [ -d "$profile" ] || refuse "The OC state or profile directory does not exist."
# The swap is a rename. Across volumes it would become a copy that can be cut
# short, leaving half an application on either side.
[ "$("$STAT" -f %d "$(dirname "$app")")" = "$("$STAT" -f %d "$transaction")" ] \
  || refuse "The application and its update files are on different volumes; replace OC by hand."
write_receipt || { reopen --update-failed; exit 1; }

if ! prepare; then
  status="failed"
  resume_installed --update-failed || failure="$failure Resume: the installed application could not be reopened."
  write_receipt
  exit 1
fi

# Moving the installed application aside is the first change. If macOS refuses
# it (an application it protects from being modified), nothing has changed yet:
# say so, rather than reporting a rollback that never had to happen.
# The flag is raised before the move, not after: an interruption between the
# two must still find its way back.
swapped=1
if ! mv "$app" "$rollback_app" || [ -e "$app" ]; then
  [ -d "$app" ] || { [ -d "$rollback_app" ] && mv "$rollback_app" "$app"; }
  swapped=0
  fail "The installed application could not be moved aside; macOS may be protecting it from changes."
  status="failed"
  resume_installed --update-failed || failure="$failure Resume: the installed application could not be reopened."
  write_receipt
  exit 1
fi

if install_candidate; then
  status="accepted"
  write_receipt
  resume_installed --updated || echo "The updated application could not be reopened automatically."
  rm -rf "$rollback_dir" "$candidate_dir" "$failed_dir"
  exit 0
fi

first_failure=$failure
if restore_previous; then
  status="rolled-back"
  failure=$first_failure
  write_receipt
  resume_installed --update-rolled-back || echo "The restored application could not be reopened automatically."
  rm -rf "$candidate_dir" "$failed_dir"
  exit 2
fi

status="rollback-failed"
failure="$first_failure Rollback: the previous application could not be restored and verified."
write_receipt
[ ! -d "$app" ] || reopen --update-failed
exit 1

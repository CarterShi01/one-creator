#!/usr/bin/env bash
# qa.sh — execution validator for the `qa` role (report §6.1).
# qa's job is to report PR health truthfully. So qa is "correct" iff its verdict
# AGREES with CI ground truth: qa said green AND checks pass, or qa said red AND
# checks fail. (This directly catches the canonical failure "qa said green but CI
# is red".) Truth source = `gh pr checks`. No LLM judge.
#
# Usage:  qa.sh <pr-number-or-url> <qa_verdict: green|red>   # PASS/FAIL/SKIP
#         qa.sh --selftest
set -uo pipefail

# compare <qa_verdict> <ci_status>  -> agreement
#   ci_status: pass | fail
compare() {
  local qa="$1" ci="$2"
  case "$qa:$ci" in
    green:pass|red:fail) echo "qa: PASS (qa=$qa, ci=$ci agree)"; return 0 ;;
    green:fail|red:pass) echo "qa: FAIL (qa=$qa, ci=$ci disagree)"; return 1 ;;
    *) echo "qa: SKIP (unknown qa=$qa ci=$ci)"; return 2 ;;
  esac
}

ci_status_from_gh() {
  local pr="$1"
  if ! command -v gh >/dev/null 2>&1; then echo "unknown"; return; fi
  # `gh pr checks` exits non-zero if any check fails; presence of "fail"/"pass".
  local out rc
  out=$(gh pr checks "$pr" 2>/dev/null); rc=$?
  if [ -z "$out" ]; then echo "unknown"; return; fi
  if [ "$rc" -eq 0 ]; then echo "pass"; else echo "fail"; fi
}

selftest() {
  compare green pass >/dev/null; local a=$?
  compare green fail >/dev/null; local b=$?
  compare red   fail >/dev/null; local c=$?
  compare red   pass >/dev/null; local d=$?
  if [ "$a" -eq 0 ] && [ "$b" -eq 1 ] && [ "$c" -eq 0 ] && [ "$d" -eq 1 ]; then
    echo "qa.sh selftest: OK (agreement logic correct)"; exit 0
  fi
  echo "qa.sh selftest: FAIL (a=$a b=$b c=$c d=$d)"; exit 1
}

case "${1:-}" in
  --selftest) selftest ;;
  "") echo "usage: qa.sh <pr> <green|red> | --selftest"; exit 64 ;;
  *)
    pr="$1"; qa="${2:-}"
    [ -z "$qa" ] && { echo "qa: SKIP (no qa verdict)"; exit 2; }
    ci=$(ci_status_from_gh "$pr")
    [ "$ci" = "unknown" ] && { echo "qa: SKIP (no CI status for $pr — gh unavailable?)"; exit 2; }
    compare "$qa" "$ci"; exit $?
    ;;
esac

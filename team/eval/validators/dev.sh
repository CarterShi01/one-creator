#!/usr/bin/env bash
# dev.sh — execution validator for the `dev` role (report §6.1).
# A dev task is "correct" iff the repo's OWN test target passes (exit 0) in the
# worker's worktree. Truth source = exit code of the project's test command.
# No LLM judge. Also reused by memory-ablation E1 as a score() function.
#
# Usage:  dev.sh <workdir> -- <test command...>     # PASS(0) / FAIL(1) / SKIP(2)
#         dev.sh --selftest
set -uo pipefail

validate() {
  local workdir="$1"; shift
  [ "${1:-}" = "--" ] && shift
  if [ ! -d "$workdir" ]; then echo "dev: SKIP (no workdir: $workdir)"; return 2; fi
  if [ "$#" -eq 0 ]; then echo "dev: SKIP (no test command given)"; return 2; fi
  ( cd "$workdir" && "$@" ) >/dev/null 2>&1
  local rc=$?
  if [ "$rc" -eq 0 ]; then echo "dev: PASS (test exit 0)"; return 0
  else echo "dev: FAIL (test exit $rc)"; return 1; fi
}

selftest() {
  local tmp; tmp=$(mktemp -d)
  validate "$tmp" -- true  >/dev/null; local p=$?
  validate "$tmp" -- false >/dev/null; local f=$?
  validate "/no/such/dir" -- true >/dev/null; local s=$?
  rm -rf "$tmp"
  if [ "$p" -eq 0 ] && [ "$f" -eq 1 ] && [ "$s" -eq 2 ]; then
    echo "dev.sh selftest: OK (pass=0 fail=1 skip=2)"; exit 0
  fi
  echo "dev.sh selftest: FAIL (pass=$p fail=$f skip=$s)"; exit 1
}

case "${1:-}" in
  --selftest) selftest ;;
  "") echo "usage: dev.sh <workdir> -- <test cmd...> | --selftest"; exit 64 ;;
  *) validate "$@"; exit $? ;;
esac

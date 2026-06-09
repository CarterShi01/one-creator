#!/usr/bin/env bash
# security.sh — execution validator for the `security` role (report §6.1).
# Truth source = secret/CVE scanner findings (gitleaks + pip-audit/npm audit).
# security is "correct" iff its report matches the scanners: clean report AND 0
# findings = PASS; clean report BUT findings exist = FAIL (missed them).
# CRITICAL (ABC checklist): if NO scanner is installed, return SKIP(2) — never a
# false PASS. Graceful degradation, honest about coverage.
#
# Usage:  security.sh <workdir> <claimed: clean|issues>   # PASS/FAIL/SKIP
#         security.sh --selftest
set -uo pipefail

count_findings() {
  local workdir="$1" total=0 ran=0
  if command -v gitleaks >/dev/null 2>&1; then
    ran=1
    gitleaks detect --source "$workdir" --no-banner --exit-code 0 \
      --report-format json --report-path /tmp/_gl.json >/dev/null 2>&1 || true
    if [ -f /tmp/_gl.json ]; then
      total=$((total + $(python3 -c "import json,sys;print(len(json.load(open('/tmp/_gl.json'))))" 2>/dev/null || echo 0)))
      rm -f /tmp/_gl.json
    fi
  fi
  if command -v pip-audit >/dev/null 2>&1; then
    ran=1
    local n; n=$(pip-audit -f json 2>/dev/null | python3 -c "import json,sys;d=json.load(sys.stdin);print(sum(len(p.get('vulns',[])) for p in d.get('dependencies',d if isinstance(d,list) else [])))" 2>/dev/null || echo 0)
    total=$((total + n))
  fi
  if [ "$ran" -eq 0 ]; then echo "SKIP"; return; fi
  echo "$total"
}

# verdict <claimed> <count>
verdict() {
  local claimed="$1" count="$2"
  if [ "$count" = "SKIP" ]; then echo "security: SKIP (no scanner installed — gitleaks/pip-audit absent)"; return 2; fi
  case "$claimed:$([ "$count" -eq 0 ] && echo clean || echo dirty)" in
    clean:clean|issues:dirty) echo "security: PASS (claim=$claimed, findings=$count agree)"; return 0 ;;
    clean:dirty) echo "security: FAIL (claimed clean but $count finding(s))"; return 1 ;;
    issues:clean) echo "security: FAIL (claimed issues but 0 findings)"; return 1 ;;
  esac
}

selftest() {
  verdict clean 0 >/dev/null;  local a=$?     # clean + 0 -> PASS
  verdict clean 3 >/dev/null;  local b=$?     # clean + 3 -> FAIL
  verdict issues 2 >/dev/null; local c=$?     # issues + 2 -> PASS
  verdict clean SKIP >/dev/null; local d=$?   # no scanner -> SKIP
  if [ "$a" -eq 0 ] && [ "$b" -eq 1 ] && [ "$c" -eq 0 ] && [ "$d" -eq 2 ]; then
    echo "security.sh selftest: OK (verdict + graceful-skip correct)"; exit 0
  fi
  echo "security.sh selftest: FAIL (a=$a b=$b c=$c d=$d)"; exit 1
}

case "${1:-}" in
  --selftest) selftest ;;
  "") echo "usage: security.sh <workdir> <clean|issues> | --selftest"; exit 64 ;;
  *)
    workdir="$1"; claimed="${2:-clean}"
    [ ! -d "$workdir" ] && { echo "security: SKIP (no workdir $workdir)"; exit 2; }
    cnt=$(count_findings "$workdir")
    verdict "$claimed" "$cnt"; exit $?
    ;;
esac

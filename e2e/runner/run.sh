#!/usr/bin/env bash
# Runner-axis aggregate harness.
#
#   ./run.sh zone0       deterministic Brain/placement/cron cases, no model spend
#   ./run.sh online      bounded production Driver cases (metered)
#   ./run.sh full        zone0 + online; skips are failures by default
#   ./run.sh endurance   production-TTL lease renewal (>45 minutes, metered only by time)
#   ./run.sh list
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MODE="${1:-full}"

ZONE0=(r0-idempotent-producer.sh r1-mode-gate.sh r2-capacity-cap.sh
       r3-lease-fencing.sh r4-hitl-resume.sh r6-kick-fallback.sh
       r7-project-isolation.sh r8-driver-degrade.sh r10-cron-migration.sh
       r11-role-fallback.sh)
ONLINE=(f3-hermes-longrun.sh f3-concurrency.sh r5-restart-recovery.sh
        r9-e2e-canary.sh r12-card-tool-policy.sh)
ENDURANCE=(r5a-lease-renewal-ttl.sh)

case "$MODE" in
  zone0) CASES=("${ZONE0[@]}");;
  online) CASES=("${ONLINE[@]}");;
  full) CASES=("${ZONE0[@]}" "${ONLINE[@]}");;
  endurance) CASES=("${ENDURANCE[@]}");;
  list)
    printf 'zone0:\n  %s\n' "${ZONE0[*]}"
    printf 'online:\n  %s\n' "${ONLINE[*]}"
    printf 'endurance:\n  %s\n' "${ENDURANCE[*]}"
    exit 0;;
  *) echo "usage: $0 {zone0|online|full|endurance|list}" >&2; exit 64;;
esac

RUN_TAG="${E2E_RUN_ID:-runner-$MODE-$(date +%Y%m%d-%H%M%S)}"
REPORT_ROOT="${OC_E2E_REPORT_ROOT:-$HERE/../report/runner-axis}"
OUT="$REPORT_ROOT/$RUN_TAG"
mkdir -p "$OUT"
: >"$OUT/results.jsonl"
export E2E_RUN_ID="$RUN_TAG" OC_E2E_REPORT_ROOT="$REPORT_ROOT"

RC=0
for script in "${CASES[@]}"; do
  printf '\n━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n'
  printf '▶ Runner E2E %s · %s\n' "$MODE" "$script"
  if ! bash "$HERE/$script"; then RC=1; fi
done

python3 - "$OUT/results.jsonl" "$OUT/summary.json" "$OUT/summary.md" "$MODE" <<'PY'
import collections, datetime, json, os, sys
source, json_path, md_path, mode = sys.argv[1:]
rows = []
for line in open(source, encoding="utf-8", errors="replace"):
    try:
        rows.append(json.loads(line))
    except (TypeError, ValueError):
        pass
counts = collections.Counter(str(row.get("status") or "unknown") for row in rows)
summary = {
    "suite": "runner-axis", "mode": mode,
    "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    "counts": dict(sorted(counts.items())), "results": rows,
}
with open(json_path, "w", encoding="utf-8") as fh:
    json.dump(summary, fh, ensure_ascii=False, indent=2)
lines = [f"# Runner E2E · {mode}", "",
         f"Total {len(rows)} · pass {counts['pass']} · fail {counts['fail']} · skip {counts['skip']}", "",
         "| step | status | evidence |", "|---|---|---|"]
for row in rows:
    evidence = str(row.get("evidence") or "").replace("|", "\\|").replace("\n", " ")
    lines.append(f"| {row.get('step','?')} | {row.get('status','?')} | {evidence} |")
with open(md_path, "w", encoding="utf-8") as fh:
    fh.write("\n".join(lines) + "\n")
print("\n".join(lines))
PY

FAILS="$(python3 -c "import json;d=json.load(open('$OUT/summary.json'));print(d['counts'].get('fail',0))")"
SKIPS="$(python3 -c "import json;d=json.load(open('$OUT/summary.json'));print(d['counts'].get('skip',0))")"
[ "$FAILS" != 0 ] && RC=1
if [ "$MODE" = full ] && [ "$SKIPS" != 0 ] && [ "${OC_RUNNER_E2E_ALLOW_SKIP:-0}" != 1 ]; then
  echo "FULL suite 包含 $SKIPS 条 skip；未满足完整在线验收。" >&2
  RC=1
fi
echo "Runner E2E receipt: $OUT/summary.md"
exit "$RC"

#!/usr/bin/env python3
"""Adapter (glue): promptfoo results.json -> eval-summary.json that the webui
Team→Calibrate view reads. Tolerant of promptfoo schema variants.

Beyond the flat rows, this now also emits the diagnostics the eval *system*
needs (report §7 steps 2-3):
  - confusion: N×N expected→actual counts. OFF-DIAGONAL = routing overlap /
    near-synonym collision (a debugging mirror, NOT a KPI — don't optimize it).
  - rare_recall: per-rare-role hit/n, so a rare role failing (e.g. mongolist
    swallowed by a domain keyword) is visible instead of drowned in the average.
  - soft_fail: the known near-synonym mis-routes, surfaced separately so a human
    decides whether to widen routing.md rather than treating them as hard misses.

And it appends a version triple to eval-history.jsonl (APPEND, never overwrite),
so a memory-bearing/dynamic system stays *comparable across runs*: each run is
stamped with the brain-memory hash + model + provider(git) version. Without this
stamp you can never attribute "did it get better" to a cause.

Usage:  python3 summarize.py results.json eval-summary.json
"""
import json, sys, datetime, os, hashlib, subprocess, collections

# Rare roles whose recall must be tracked individually: low support in the golden
# set means their failures vanish in the global average. (Mirrors report §7-2.)
RARE_ROLES = [
    "mongolist", "seo", "growth", "finance",
    "social-media", "market-researcher", "researcher",
]

# Known near-synonym mis-routes (expected, actual): treated as SOFT failures —
# the boundary is genuinely fuzzy, a human decides if routing.md should widen.
SOFT_FAIL = {
    ("researcher", "architect"),
    ("market-researcher", "mongolist"),
    ("social-media", "content-writer"),
    ("growth", "designer"),
}

# Hash the BRAIN memory that is injected into Hermes and actually steers routing
# (not the CC hand's auto-memory). Overridable for ablation runs.
MEMORY_PATH = os.environ.get(
    "OC_BRAIN_MEMORY",
    os.path.expanduser("~/workspace/one-creator/hermes-home/memories/MEMORY.md"),
)


def _memory_hash(path=MEMORY_PATH):
    try:
        with open(path, "rb") as fh:
            return hashlib.sha256(fh.read()).hexdigest()[:16]
    except OSError:
        return "missing"


def _git_short_head():
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True, text=True,
        ).stdout.strip()
        return out or "nogit"
    except OSError:
        return "nogit"


def parse_rows(data):
    """Flatten promptfoo results into [{task, expected, actual, ok}]."""
    res = (data.get("results", {}) or {}).get("results") or data.get("results") or []
    rows = []
    for r in res:
        v = r.get("vars", {}) or {}
        task = v.get("task") or (r.get("prompt", {}) or {}).get("raw") or ""
        expected = v.get("expected_role") or ""
        resp = r.get("response", {}) or {}
        actual = (resp.get("output") or r.get("output") or "").strip()
        ok = r.get("success")
        if ok is None:
            ok = (actual == expected)
        rows.append({"task": task, "expected": expected,
                     "actual": actual, "ok": bool(ok)})
    return rows


def build_summary(rows, sample=False):
    """Assemble the eval-summary.json payload incl. the new diagnostics."""
    roles = sorted({r["expected"] for r in rows} | {r["actual"] for r in rows})

    # Confusion matrix (expected -> actual -> count). Off-diagonal is the signal.
    M = collections.defaultdict(lambda: collections.defaultdict(int))
    for r in rows:
        M[r["expected"]][r["actual"]] += 1
    confusion = {e: dict(M[e]) for e in sorted(M)}

    # Per-rare-role recall.
    rare_recall = {
        role: {
            "hit": sum(1 for r in rows if r["expected"] == role and r["ok"]),
            "n": sum(1 for r in rows if r["expected"] == role),
        }
        for role in RARE_ROLES
    }

    # Soft failures (known fuzzy boundaries) split out from hard misses.
    soft = [r for r in rows
            if not r["ok"] and (r["expected"], r["actual"]) in SOFT_FAIL]
    hard = [r for r in rows
            if not r["ok"] and (r["expected"], r["actual"]) not in SOFT_FAIL]

    n = len(rows)
    ok = sum(1 for r in rows if r["ok"])
    return {
        "generated": datetime.date.today().isoformat(),
        "engine": "promptfoo",
        "provider": os.environ.get("OC_ROUTER_MODE", "cto-router"),
        "sample": sample,
        "total": {"ok": ok, "n": n,
                  "pct": round(100 * ok / n, 1) if n else 0.0},
        "rows": rows,
        "confusion": confusion,        # off-diagonal = overlap mirror (not a KPI)
        "rare_recall": rare_recall,    # rare-role failures stay visible
        "soft_fail": soft,             # fuzzy near-synonym mis-routes
        "hard_fail": hard,             # genuine wrong routes
    }


def append_history(summary):
    """Append a version-stamped record so dynamic runs stay comparable.

    Writes to eval-history.jsonl (APPEND). eval-summary.json stays a single
    'latest snapshot' that summarize() overwrites — the history is the audit log.
    """
    total = summary["total"]
    record = {
        "generated": summary["generated"],
        "memory_hash": _memory_hash(),
        "model_version": os.environ.get("CLAUDE_MODEL", "unknown"),
        "provider_version": _git_short_head(),
        "router_mode": summary["provider"],
        "ok": total["ok"],
        "n": total["n"],
        "pct": total["pct"],
    }
    hist = os.environ.get(
        "OC_EVAL_HISTORY",
        os.path.join(os.path.dirname(os.path.abspath(__file__)),
                     "eval-history.jsonl"),
    )
    with open(hist, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record


def main():
    src = sys.argv[1] if len(sys.argv) > 1 else "results.json"
    dst = sys.argv[2] if len(sys.argv) > 2 else "eval-summary.json"
    sample = "--sample" in sys.argv
    with open(src, encoding="utf-8") as fh:
        data = json.load(fh)
    rows = parse_rows(data)
    summary = build_summary(rows, sample=sample)

    # eval-summary.json = latest snapshot (overwrite is intentional & correct).
    with open(dst, "w", encoding="utf-8") as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=2)

    # eval-history.jsonl = comparable audit log (append, never overwrite).
    rec = append_history(summary)

    t = summary["total"]
    print(f"wrote {dst}: {t['ok']}/{t['n']} correct ({t['pct']:.0f}%)  "
          f"| soft_fail={len(summary['soft_fail'])} hard_fail={len(summary['hard_fail'])} "
          f"| history+1 @ memory={rec['memory_hash']} model={rec['model_version']}")


if __name__ == "__main__":
    main()

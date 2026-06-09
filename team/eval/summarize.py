#!/usr/bin/env python3
"""Adapter (glue, ~20 lines): promptfoo results.json -> flat eval-summary.json
that the webui Team→Calibrate view reads. Tolerant of promptfoo schema variants.

Usage:  python3 summarize.py results.json eval-summary.json
"""
import json, sys, datetime


def main() -> None:
    src = sys.argv[1] if len(sys.argv) > 1 else "results.json"
    dst = sys.argv[2] if len(sys.argv) > 2 else "eval-summary.json"
    data = json.load(open(src, encoding="utf-8"))
    # promptfoo nests results under results.results (v0.x) or top-level results.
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
        rows.append({"task": task, "expected": expected, "actual": actual, "ok": bool(ok)})
    out = {
        "generated": datetime.date.today().isoformat(),
        "engine": "promptfoo",
        "provider": "cto-router",
        "rows": rows,
    }
    json.dump(out, open(dst, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    n = len(rows); ok = sum(1 for x in rows if x["ok"])
    print(f"wrote {dst}: {ok}/{n} correct ({(100*ok/n if n else 0):.0f}%)")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Offline, dependency-free eval runner — the promptfoo-equivalent for CI/selfcheck.

promptfoo (npx) is the CANONICAL production runner (see promptfooconfig*.yaml).
But it needs node + network to `npx promptfoo@latest`. This script reproduces
exactly the one assertion promptfoo makes here — call the exec provider per row,
compare its output to expected_role (type: equals) — so the whole pipeline runs
and self-checks with nothing but python3.

It emits results.json in promptfoo's shape, so summarize.py consumes either source
identically.

Usage:  python3 run_local.py <golden.csv> <results.json> [provider_cmd...]
        default provider = "python3 router_provider.py"
"""
import csv, json, sys, subprocess, os

HERE = os.path.dirname(os.path.abspath(__file__))


def run(csv_path, out_path, provider):
    results = []
    with open(csv_path, encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            task = (row.get("task") or "").strip()
            expected = (row.get("expected_role") or "").strip()
            if not task:
                continue
            proc = subprocess.run(
                [*provider, task], capture_output=True, text=True, cwd=HERE,
            )
            actual = (proc.stdout or "").strip()
            results.append({
                "vars": {"task": task, "expected_role": expected},
                "response": {"output": actual},
                "success": actual == expected,
            })
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump({"results": {"results": results}}, fh,
                  ensure_ascii=False, indent=2)
    ok = sum(1 for r in results if r["success"])
    print(f"run_local: {ok}/{len(results)} pass -> {out_path}")


def main():
    csv_path = sys.argv[1] if len(sys.argv) > 1 else "golden.csv"
    out_path = sys.argv[2] if len(sys.argv) > 2 else "results.json"
    provider = sys.argv[3:] or ["python3", "router_provider.py"]
    run(csv_path, out_path, provider)


if __name__ == "__main__":
    main()

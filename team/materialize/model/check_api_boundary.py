#!/usr/bin/env python3
"""Gate: `api` is the only public gate into materialize.

Two levels. A hard gate (exit 1): product code may not import materialize's
internal modules directly or manipulate sys.path into its subdirectories —
always `from materialize import api`. A report-only level (never fails): a
subprocess call into an internal script by path string is flagged for a later
migration to api.compile()/api.deploy(); a selftest or e2e running an internal
script directly is allowed.

Usage: python3 team/materialize/model/check_api_boundary.py
"""
import os
import re
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.dirname(os.path.dirname(os.path.dirname(_HERE)))

_HARD = [
    re.compile(r'^\s*import\s+(roster_resolver|oc_paths|oc_usage|projector|manifest|emit|plugins)\b'),
    re.compile(r'sys\.path\.insert\([^)]*materialize["\']?\s*,\s*["\'](resolve|render|assemble|check|state|views)'),
]
_SUBPROC = re.compile(r'materialize/(resolve|render|assemble|check|state|views)/[a-z_-]+\.py'
                      r'|materialize["\']?\s*,\s*["\'](resolve|render|assemble|check|state|views)["\']')
_SCAN = ["brain-mcp", "team/team-ops", "team/eval", "external", "workflows", "scripts"]
_SKIP_DIRS = {"vendor", "reference", ".gen", "__pycache__", "node_modules", "tests"}


def _is_test(rel):
    b = os.path.basename(rel)
    return b.startswith("selftest") or "/tests/" in rel or rel.startswith("e2e/") or b.startswith("test_")


def main():
    hard, soft = [], []
    for top in _SCAN:
        base = os.path.join(_REPO, top)
        if not os.path.isdir(base):
            continue
        for dp, dn, fn in os.walk(base):
            dn[:] = [d for d in dn if d not in _SKIP_DIRS]
            for f in fn:
                if not f.endswith(".py"):
                    continue
                p = os.path.join(dp, f)
                rel = os.path.relpath(p, _REPO)
                lines = open(p, encoding="utf-8", errors="ignore").read().splitlines()
                for i, line in enumerate(lines, 1):
                    if line.lstrip().startswith("#") or "回落" in line or "fallback" in line.lower():
                        continue
                    if not _is_test(rel) and any(pat.search(line) for pat in _HARD):
                        hard.append(f"{rel}:{i}  {line.strip()[:70]}")
                    elif not _is_test(rel) and _SUBPROC.search(line):
                        soft.append(rel)

    if soft:
        n = len(set(soft))
        print(f"· 阶段2待收口(subprocess 路径,非硬门):{n} 文件仍按路径调 materialize 脚本 "
              f"→ 待经 api.compile()/api.deploy();{sorted(set(soft))}")
    if hard:
        print("✗ 门④破损:产品代码裸捅 materialize 内部(应 `from materialize import api`):")
        for v in sorted(set(hard)):
            print("   " + v)
        sys.exit(1)
    print("✓ 门④:产品代码零裸捅 materialize 内部(唯一门 = api)。import 耦合清零(阶段1达成)。")


if __name__ == "__main__":
    main()

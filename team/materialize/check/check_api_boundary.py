#!/usr/bin/env python3
"""check_api_boundary.py — ADR 0055 验收门④:api 是 materialize 的唯一公共门。

分两级(阶段渐进,门只硬守已达成的不变式,余项透明报):
  ★ 硬门(exit 1):**产品代码**(非测试 .py)不得裸 `import roster_resolver/oc_paths/oc_usage/
     projector/manifest/emit`,也不得 `sys.path.insert(.../materialize/<子目录>)` —— 一律 `from materialize import api`。
     这条是阶段1达成的"import 耦合清零",守死"耦合在契约不在文件路径"。
  · 报告(不 fail):产品代码里 subprocess 调 materialize/<子目录>/*.py 的**路径串**(gen-profiles/
     gen-portal-view 等)= 阶段2待经 api.compile()/api.deploy() 收口;测试(selftest/e2e)白盒直跑内部脚本 = 容许。

用法:python3 team/materialize/check/check_api_boundary.py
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

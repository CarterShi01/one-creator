#!/usr/bin/env python3
"""A design-doc-vs-reality consistency gate.

A deleted or renamed thing must not still be written as current truth by an
active design doc. Only fixed active-truth docs are scanned, never ADRs (frozen
decision records) or archived plans/research (history). Any line naming a deleted
item is red, unless it carries a migration/historical marker.

Non-zero exit means drift; CI runs it whenever team/docs change.

Usage: python3 team/team-ops/check_doc_drift.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
_TEAM = os.path.dirname(HERE)
ROOT = os.path.dirname(_TEAM)   # the repo root, one level above team/

# Deleted or renamed things; appearing in an active doc is drift.
DENY = ["tools.yaml", "capability-descriptions.yaml", "bridge/plugins.yaml", "capability_projector",
        "hermes-patches", "scripts/up.sh", "scripts/ensure-api-server", "scripts/notebook",
        "scripts/lark-refresh", "scripts/notion-import", "docker/hermes-agent", "docker/hermes-webui",  # moved to infra/
        "capability-scope.yaml", "capability_scope.py"]

# Markers permitted on a line: historical/migration context, not drift.
MARKERS = ["ADR 0036", "0036", "ADR 0034", "0034", "旧", "合一", "合并", "取代", "归档", "决策史",
           "landed", "superseded", "已落地", "已退役", "退役", "原 "]

# Only these active-truth docs are scanned, relative to the repo root.
ACTIVE_DOCS = [
    "docs/design/1-citizens/team.md",
    "docs/design/4-distribution/distribution.md",
    "docs/design/2-interfaces/interfaces.md",
    "docs/design/1-citizens/team.md",
    "team/README.md",
    "team/docs/HANDS.md",
    # the team-ops / team-builder operating surface is active truth too
    "team/governance/methodology/STEWARDSHIP.md",
    "agent-profile/system/skills/team-ops-lifecycle.md",
    "agent-profile/system/policies/team-builder.md",
    "agent-profile/system/skills/infra-ops-lifecycle.md",
    "agent-profile/system/policies/infra-manager.md",
    "distribution/entrypoints/README.md",
    "docs/design/2-interfaces/interfaces.md",
    "domain/README.md",
    "agent-profile/README.md",
    "distribution/README.md",
]


def main():
    errs = []
    for rel in ACTIVE_DOCS:
        p = os.path.join(ROOT, rel)
        if not os.path.isfile(p):
            continue
        for i, line in enumerate(open(p, encoding="utf-8"), 1):
            for tok in DENY:
                if tok in line and not any(m in line for m in MARKERS):
                    errs.append(f"{rel}:{i}  仍引用已删件 {tok!r}(无迁移标记)→ 改成 capability catalog/manifest.py/projector.py 或加 ADR 0036 说明")
    print("=== check_doc_drift(设计文档↔现实一致)===")
    print(f"扫 {len(ACTIVE_DOCS)} 个活跃真相文档 · deny={DENY}")
    if errs:
        for e in errs:
            print("  ✗", e)
        print(f"FAIL: {len(errs)} 处文档漂移")
        return 1
    print("✓ PASS:活跃设计文档无已删件的裸引用")
    return 0


if __name__ == "__main__":
    sys.exit(main())

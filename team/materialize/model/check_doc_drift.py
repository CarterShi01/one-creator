#!/usr/bin/env python3
"""check_doc_drift.py — 设计文档↔现实一致性闸(防"声明↔现实漂移",ADR 0036)。

被删/改名的件不该再被【活跃设计文档】当**当前真相**写。规则:
  · 扫描固定的活跃真相文档(下方 ACTIVE_DOCS),不扫 ADR(冻结决策档)/ 已归档 plan / research(历史档)。
  · 任一行提到 DENY 里的已删件名 → 红,**除非**该行带迁移/历史标记(MARKERS:ADR 0036 / 旧 / 合一 / 取代 / 归档 / 决策史 / landed / superseded)。
非零退出 = 漂移。CI(team-roster-validate)在改 team/docs 时跑。

用法:python3 team/materialize/model/check_doc_drift.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
_TEAM = HERE                                     # 向上找 team/(深度无关:materialize/model/ 下)
while os.path.basename(_TEAM) != "team" and _TEAM != os.path.dirname(_TEAM):
    _TEAM = os.path.dirname(_TEAM)
ROOT = os.path.dirname(_TEAM)   # repo 根 = team/ 的上一级

# 已删/改名的件(ADR 0036 三表合一 + projector 改名;ADR 0034 capability-scope 退役);出现在活跃文档=漂移。
DENY = ["tools.yaml", "capability-descriptions.yaml", "bridge/plugins.yaml", "capability_projector",
        "hermes-patches", "scripts/up.sh", "scripts/ensure-api-server", "scripts/notebook",
        "scripts/lark-refresh", "scripts/notion-import", "docker/hermes-agent", "docker/hermes-webui",  # ADR 0058 迁 infra/
        "capability-scope.yaml", "capability_scope.py"]

# 允许标记:带这些的行=历史/迁移语境,不算漂移。
MARKERS = ["ADR 0036", "0036", "ADR 0034", "0034", "旧", "合一", "合并", "取代", "归档", "决策史",
           "landed", "superseded", "已落地", "已退役", "退役", "原 "]

# 只扫这些"活跃真相源"文档(相对 repo 根)。
ACTIVE_DOCS = [
    "docs/design/team-meta-model.md",
    "docs/design/platform-projection.md",
    "docs/design/system-model.md",
    "docs/design/team-roster.md",
    "team/README.md",
    "team/docs/HANDS.md",
    # team-ops / team-builder 操作面也是活跃真相源(此前漂移未被守卫,2026-06-21 纳入)
    "team/team-ops/methodology/STEWARDSHIP.md",
    "team/core/skills/team-ops-lifecycle.md",
    "team/core/roles/team-builder.md",
    "team/core/skills/infra-ops-lifecycle.md",
    "team/core/roles/infra-manager.md",
    "team/materialize/compile/cc/README.md",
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

#!/usr/bin/env python3
"""Behavioural gate over procedures. See docs/design/6-infra/infra.md §5.

    python3 oc_app/domains/infra/assets/infra-ops/selftest_procedures.py

A procedure declares an end state, not steps, so `produces − reality` is what you
are still missing. This gate watches five things:

    1. exemplars are self-consistent — every completed instance's diff is always
                                       empty. This is the foundation of all trust
    2. produces is verifiable — each entry must be decidable against api's read surface
    3. undone work reports gaps — negative case: a non-existent subject must report
                                  every gap
    4. each gap carries a why — saying what is missing without why says nothing
    5. exemplars really exist

The first is the foundation: one unverifiable `produces` entry (a step with no
landing point in the graph, such as "go configure a gateway route") makes even a
completed instance report a gap, nobody trusts that diff again, and the whole
"infra tells you how to do this" capability degrades into noise. So unverifiable
steps go in `gates`/`refs`, and this gate enforces that discipline.

Read-only. stdlib + PyYAML; no jsonschema needed.
"""
import os
import sys

# oc_app/domains/infra/assets/<dir>/ → repo root
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

from oc_app.domains.infra.infrastructure import declarations as decl   # noqa: E402
from oc_app.domains.infra.infrastructure.declarations import (        # noqa: E402
    InfraDeclarationRepository)

DECLARATIONS = InfraDeclarationRepository()

OK = []


def chk(label, cond, got=None):
    print(("  ✓ " if cond else "  ✗ ") + label + ("" if cond else "\n      got: %r" % (got,)))
    OK.append(bool(cond))


def main():
    specs = DECLARATIONS.procedures()
    chk("至少有一条规程", bool(specs), len(specs))

    for spec in specs:
        name = spec["name"]
        print("── %s · %s ──────────────────────────────" % (name, spec["title"]))

        print("  ① exemplar 自洽(差集恒为空)")
        for exemplar in spec.get("exemplars") or []:
            diff = DECLARATIONS.procedure_diff(name, exemplar)
            chk("exemplar %r 满足它自己的规程" % exemplar, not diff["missing"],
                [m["want"] for m in diff["missing"]])
            chk("exemplar %r 的 satisfied 覆盖全部 produces" % exemplar,
                len(diff["satisfied"]) == len(spec["produces"]),
                (len(diff["satisfied"]), len(spec["produces"])))

        print("  ② produces 只写可验证的")
        kinds = {p["kind"] for p in spec["produces"]}
        chk("kind 全在闭集内",
            kinds <= {"component", "capability", "expectation", "edge"}, sorted(kinds))
        chk("每条 produces 都带 why(差集要能解释自己)",
            all(p.get("why") for p in spec["produces"]),
            [p for p in spec["produces"] if not p.get("why")])

        print("  ③ 负例:没做过的 subject 必须报出全部缺口")
        probe = "oc-selftest-nonexistent"
        diff = DECLARATIONS.procedure_diff(name, probe)
        chk("未做过的 subject 差集 == produces 全集",
            len(diff["missing"]) == len(spec["produces"]) and not diff["satisfied"],
            (len(diff["missing"]), len(spec["produces"]), diff["satisfied"]))

        print("  ④ 每条差都带 why")
        chk("missing 的每条都能解释自己",
            all(m.get("why") for m in diff["missing"]),
            [m for m in diff["missing"] if not m.get("why")])

        print("  ⑤ 差集要给出可照抄的实例与硬门")
        chk("返回 exemplars(agent 照着展开子图,不读散文)", bool(diff["exemplars"]))
        chk("subject 自己不出现在 exemplars 里",
            probe not in diff["exemplars"], diff["exemplars"])
        chk("gates 被带出来(不可验证的步骤归这里,不进 produces)",
            isinstance(diff["gates"], list))

    print("── ⑥ 规程里的 exemplar 必须真实存在 ──────────────")
    comps = {c["name"] for c in DECLARATIONS.raw()["components"]}
    for spec in specs:
        for exemplar in spec.get("exemplars") or []:
            # Convention: the capability is `<subject>` and the component carrying it is `<subject>-mcp`.
            chk("exemplar %r 有对应组件" % exemplar, "%s-mcp" % exemplar in comps,
                sorted(n for n in comps if exemplar in n))

    print("── ⑦ 未知规程名要响亮地失败 ──────────────────────")
    try:
        DECLARATIONS.procedure_diff("no-such-procedure", "x")
        chk("未知规程名抛 KeyError", False, "没抛")
    except KeyError:
        chk("未知规程名抛 KeyError(不静默返回空)", True)

    print("\ninfra procedures selftest: %d 过 · %d 败" % (sum(OK), len(OK) - sum(OK)))
    return all(OK)


if __name__ == "__main__":
    sys.exit(0 if main() else 1)

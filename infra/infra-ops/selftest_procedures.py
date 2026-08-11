#!/usr/bin/env python3
"""规程的行为闸(`docs/design/infra-ontology.md` §五)。

    python3 infra/infra-ops/selftest_procedures.py

## 它守什么

规程写**终态**不写步骤,于是 `produces − 现状` 就是"你还差什么"。这份闸盯住五件事:

    ① exemplar 自洽      ★ **每个已完成实例的差集恒为空** —— 这是全部信任的地基
    ② produces 可验证    每条都必须能对着 api 的读面判真假
    ③ 未做的会报差       负例:一个不存在的 subject 必须报出全部缺口
    ④ 每条差带 why       只说"差什么"不说"为什么"等于没说
    ⑤ exemplar 真实存在  写在规程里的实例必须是真的

第 ① 条是这套设计的**地基**:一旦某条 `produces` 不可验证(比如"去 gateway 配路由"
这种图上没有落点的步骤),已完成的实例也会报差 —— 那份差集就再没人信,
整个"依托 infra 告诉你怎么做"的能力立刻退化成噪音。
所以不可验证的步骤只能进 `gates`/`refs`,**这条闸就是那道纪律的执行者**。

## 它只读

不写任何文件、不改任何声明。依赖面:stdlib + PyYAML,**不需要 jsonschema**。
"""
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

from infra import api                                              # noqa: E402

OK = []


def chk(label, cond, got=None):
    print(("  ✓ " if cond else "  ✗ ") + label + ("" if cond else "\n      got: %r" % (got,)))
    OK.append(bool(cond))


def main():
    specs = api.procedures()
    chk("至少有一条规程", bool(specs), len(specs))

    for spec in specs:
        name = spec["name"]
        print("── %s · %s ──────────────────────────────" % (name, spec["title"]))

        print("  ① exemplar 自洽(差集恒为空)")
        for exemplar in spec.get("exemplars") or []:
            diff = api.procedure_diff(name, exemplar)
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
        diff = api.procedure_diff(name, probe)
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
    comps = {c["name"] for c in api._raw_model()["components"]}
    for spec in specs:
        for exemplar in spec.get("exemplars") or []:
            # 约定:能力叫 `<subject>`,承载它的组件叫 `<subject>-mcp`。
            chk("exemplar %r 有对应组件" % exemplar, "%s-mcp" % exemplar in comps,
                sorted(n for n in comps if exemplar in n))

    print("── ⑦ 未知规程名要响亮地失败 ──────────────────────")
    try:
        api.procedure_diff("no-such-procedure", "x")
        chk("未知规程名抛 KeyError", False, "没抛")
    except KeyError:
        chk("未知规程名抛 KeyError(不静默返回空)", True)

    print("\ninfra procedures selftest: %d 过 · %d 败" % (sum(OK), len(OK) - sum(OK)))
    return all(OK)


if __name__ == "__main__":
    sys.exit(0 if main() else 1)

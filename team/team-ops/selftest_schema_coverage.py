#!/usr/bin/env python3
"""team:类 vs `core/*.schema.json` 的**覆盖对账**(ADR 0103 B4 · G8-2)。

    python3 team/team-ops/selftest_schema_coverage.py

## 它证明的不是「可以删 schema」,而是「**还不能删**」

goal 的 G8-2 走完了同一道门:构造式反证全绿 ⇒ 类是 schema 的超集 ⇒ 删掉两份 JSON Schema。
**team 走不通** —— 本文件把那个结论钉成机器断言,免得下一个人凭"goal 能删所以 team 也能"
顺手删掉。

实测(2026-08-10):**11 条约束,类接住 6 条、漏 5 条**。漏掉的全部是**嵌套 payload 形状**:

    bind[]        必须是 resourceRef(元素结构)
    mcp           additionalProperties:false + transport enum
    hook.intent   enum
    command       additionalProperties:false

根因是基座的字段系统**表达不了嵌套对象的内部结构**:`mcp: dict` 反射成
`{"type": "object"}` 就到头了,里面有哪些键、各是什么形状,`Field` 没有地方放。
goal 的字段全是**扁平标量与标量列表**,所以它碰不到这堵墙。

⇒ **在基座长出「嵌套对象契约」之前,team 的两份 schema 是不可替代的约束来源。**
它们不是历史包袱,是今天唯一还拦得住这五类违例的东西。

## 这个文件的两个用途

① **回归**:哪天类真的长出了嵌套契约,`missed` 会掉到 0 —— 那时这条会**主动提醒**可以删了;
② **防误删**:在那之前,它是"为什么 team 还留着 schema"的可执行答案。
"""
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

from team.model import Resource, Role                                  # noqa: E402

_ROLE = {"name": "probe-role", "labels": {"hand": "hermes", "project": "*"},
         "description": "d"}
_RES = {"name": "probe-res", "labels": {"kind": "skill", "hand": "*", "project": "*"},
        "description": "d"}

# (类, 基准行, 违例覆盖, 这条对应 schema 里的哪一句, 今天类接不接得住)
CASES = [
    (Role, _ROLE, {"name": "Bad Name"}, "roster: role.name pattern", True),
    (Role, _ROLE, {"description": ""}, "roster: role.description 非空", True),
    (Role, _ROLE, {"labels": {}}, "roster: labels.hand 硬轴", True),
    (Role, _ROLE, {"bind": "not-a-list"}, "roster: bind 必须是 array", True),
    (Role, _ROLE, {"bind": [{"bogus": "x"}]}, "roster: bind[] 必须是 resourceRef", False),
    (Resource, _RES, {"labels": {"hand": "*"}}, "catalog: labels.kind required", True),
    (Resource, _RES, {"name": ""}, "catalog: name minLength 1", True),
    (Resource, _RES, {"mcp": {"transport": "carrier-pigeon"}},
     "catalog: mcp.transport enum", False),
    (Resource, _RES, {"mcp": {"bogus": 1}},
     "catalog: mcp additionalProperties=false", False),
    (Resource, _RES, {"hook": {"intent": "whenever"}}, "catalog: hook.intent enum", False),
    (Resource, _RES, {"command": {"bogus": 1}},
     "catalog: command additionalProperties=false", False),
]


def main():
    surprises = []
    caught = 0
    for cls, base, bad, label, expected in CASES:
        row = dict(base)
        row.update(bad)
        try:
            errors = cls._from_row(row).check()
        except Exception as error:                                     # noqa: BLE001
            errors = ["构造期抛:%s" % type(error).__name__]
        got = bool(errors)
        caught += got
        mark = "✓" if got else "·"
        print("  %s %-46s %s" % (mark, label,
                                 (errors[0][:60] if errors else "【类接不住 —— schema 在守】")))
        if got != expected:
            surprises.append((label, expected, got))

    missed = len(CASES) - caught
    print("\n类接住 %d / 漏 %d(漏的全部是嵌套 payload 形状)" % (caught, missed))

    if surprises:
        # 两个方向都要喊:
        #  · 本该接住却漏了 → 类的约束被改坏了,回归意义;
        #  · 本该漏却接住了 → 基座长出嵌套契约了,**该重新评估能不能删 schema**。
        print("\n✗ 与记录不符,请重新评估 G8-2:")
        for label, expected, got in surprises:
            print("   %-46s 记录=%s 实测=%s" % (label, expected, got))
        return 1

    if missed:
        print("⇒ team/core/*.schema.json **不可删** —— 它是这 %d 类违例今天唯一的岗。" % missed)
    else:
        print("⇒ 类已是 schema 的超集,可以走 G8-2 删 schema 了(记得先逐条复核)。")
    return 0


if __name__ == "__main__":
    sys.exit(main())

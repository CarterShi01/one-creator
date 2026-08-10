#!/usr/bin/env python3
"""team:类 vs `core/*.schema.json` 的**覆盖对账**(ADR 0103 B4 · G8-2)。

    python3 team/team-ops/selftest_schema_coverage.py

## 它证明的不是「可以删 schema」,而是「**还不能删**」

goal 的 G8-2 走完了同一道门:构造式反证全绿 ⇒ 类是 schema 的超集 ⇒ 删掉两份 JSON Schema。
**team 走不通** —— 本文件把那个结论钉成机器断言,免得下一个人凭"goal 能删所以 team 也能"
顺手删掉。

⚠️ **2026-08-11 更正**:下面这段"漏 5 条"的记录**已过期**。基座在 `93f78aa2` 就长出了
`shape=`(lane-a 交接单 020 §1 告知过并给了可粘的形状),`team/model.py` 补上之后
**11 条全部接住**。但 schema 仍不可删 —— 真正的理由在文件末尾:`roster.yaml` 的
`bindings`/`defaults`/`team` 三个顶层键**根本不是公民**,而 `validate_roster.py`
校验的是整份文档。

> 这条记录本身就是教训:**结论被机械化了,前提没有。** 断言会自己跑、会自己红,
> 可它守的是一个人写下的判断;判断过期了,断言只会更用力地捍卫错误。

历史记录(2026-08-10,已不成立):**11 条约束,类接住 6 条、漏 5 条**,漏掉的是嵌套 payload 形状:

    bind[]        必须是 resourceRef(元素结构)
    mcp           additionalProperties:false + transport enum
    hook.intent   enum
    command       additionalProperties:false

根因是基座的字段系统**表达不了嵌套对象的内部结构**:`mcp: dict` 反射成
`{"type": "object"}` 就到头了,里面有哪些键、各是什么形状,`Field` 没有地方放。
goal 的字段全是**扁平标量与标量列表**,所以它碰不到这堵墙。

⇒ (历史结论,已被上面的更正取代。)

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

_ROSTER_TOP_KEYS = ("team", "defaults", "bindings", "roles")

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
    (Role, _ROLE, {"bind": [{"bogus": "x"}]}, "roster: bind[] 必须是 resourceRef", True),
    (Resource, _RES, {"labels": {"hand": "*"}}, "catalog: labels.kind required", True),
    (Resource, _RES, {"name": ""}, "catalog: name minLength 1", True),
    (Resource, _RES, {"mcp": {"transport": "carrier-pigeon"}},
     "catalog: mcp.transport enum", True),
    (Resource, _RES, {"mcp": {"bogus": 1}},
     "catalog: mcp additionalProperties=false", True),
    (Resource, _RES, {"hook": {"intent": "whenever"}}, "catalog: hook.intent enum", True),
    (Resource, _RES, {"command": {"bogus": 1}},
     "catalog: command additionalProperties=false", True),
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
    print("\n类接住 %d / 漏 %d" % (caught, missed))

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
        return 0

    # ── 条目级已归零之后,真正的判据是**文档信封** ─────────────────────────
    #
    # ★ 2026-08-11:`shape=` 接上之后 11 条全部由类接住,`missed` 归零 ——
    #   但**schema 仍然不可删**,理由换了一个,而且这个理由从一开始就在,只是当时没看见:
    #
    #   `roster.yaml` 有四个顶层键,类只覆盖其中一个:
    #       team · defaults · bindings · roles
    #                          ^^^^^^^^   ^^^^^ ← 只有这个是公民(Role)
    #
    #   `bindings` 是「哪个 selector 给哪些角色发什么资源」的规则表(schema 里有完整的
    #   `$defs/binding`),**它根本不是公民** —— 没有类,也不该有(它不是一个"东西",
    #   是一条规则)。`team`/`defaults` 同理。
    #
    #   ⇒ 类与 schema 的关系不是"超集/子集",是**两个不同粒度**:
    #     类管**一条 Role/Resource 长什么样**;schema 还管**整份文档长什么样**。
    #     条目级归零只证明了前者。
    envelope = [k for k in _ROSTER_TOP_KEYS if k != "roles"]
    print("\n⇒ 条目级约束已全部由类接住,但 **schema 仍不可删**:")
    print("   `roster.yaml` 的 %s 三个顶层键没有类(bindings 是规则不是公民),"
          % "/".join(envelope))
    print("   `validate_roster.py` 用 jsonschema 校验的是**整份文档**,不是逐条。")
    print("   另:两份 schema 带 3156 字成文推理,类上一条 description 都没有(同 ADR 0108)。")
    return 0


if __name__ == "__main__":
    sys.exit(main())

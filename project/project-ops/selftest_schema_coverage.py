#!/usr/bin/env python3
"""`project.schema.json` 能不能删 —— 两个方向都验(ADR 0103 · A-3 · G8)。

    python3 project/project-ops/selftest_schema_coverage.py

## 两个方向

  **反证**  对每条 schema 约束造一个违例,断言 `Project.check()` 抓得到。
            比「拿现有数据跑一遍」强 —— 后者只证明现状合法,不证明违例会被拒。
  **对账**  反射出的 schema 与手写那份**逐字段逐约束**比。
            反证证明「约束都在」,对账证明「**没有多出来的**」——
            只做前者,一次手滑加严会静默拒掉合法存量,而那只在生产里现形。

## 依赖面

stdlib。**不需要 `jsonschema`** —— 这正是把契约挪进声明层换来的:
判断"这份 schema 还有没有用"这件事,自己不再需要那份 schema 的运行时。

## 删之前还要看第三件

`validate_projects.py` 的 S1-schema 那一档仍在读它。删 schema 意味着那一档
改由 `Project.check_all()` 顶 —— 覆盖是够的(本文件证明),但**那是一次行为替换**,
要跟着改校验器,不是只删文件。
"""
import json
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

from domain import schema as reflect                                  # noqa: E402
from project.model import Project                                     # noqa: E402

OK = []
SCHEMA = os.path.join(REPO, "project", "core", "project.schema.json")


def chk(label, cond, got=None):
    print(("  ✓ " if cond else "  ✗ ") + label + ("" if cond else "\n      got: %r" % (got,)))
    OK.append(bool(cond))


def base():
    return {"slug": "parity-probe", "title": "探针", "category": "lab",
            "area": "amplifier", "description": "一条合法的项目声明。",
            "division": None, "exposure": "private", "members": [],
            "board": None, "goals": None}


def errors(**changes):
    row = {k: v for k, v in {**base(), **changes}.items() if v is not _DELETE}
    return Project._from_row(row).check()


class _Delete:
    def __repr__(self):
        return "<删掉这个键>"


_DELETE = _Delete()


def rejects(label, **changes):
    found = errors(**changes)
    chk(label, bool(found), found)


def accepts(label, **changes):
    found = errors(**changes)
    chk(label, not found, found)


def main():
    print("── 基准 ────────────────────────────────────────────────────")
    chk("① 合法声明零错误", not errors(), errors())

    print("── 反证:每条 schema 约束一个违例 ──────────────────────────")
    rejects("② slug 形状非法要拒", slug="Bad Slug")
    rejects("③ title 空要拒", title="")
    rejects("③ title 超 80 要拒", title="x" * 81)
    accepts("③ title 恰好 80 放行", title="x" * 80)
    rejects("④ description 空要拒", description="")
    rejects("⑤ area 形状非法要拒", area="NOT_A_SLUG")
    rejects("⑥ exposure 越出闭集要拒", exposure="secret")
    rejects("⑦ members 元素形状非法要拒", members=["Not A Member"])
    rejects("⑧ members 超 200 要拒", members=["m%d" % i for i in range(201)])
    rejects("⑨ members 重复要拒", members=["a", "a"])
    rejects("⑩ board 形状非法要拒", board="Bad Board")
    rejects("⑪ goals 元素形状非法要拒", goals=["Not A Goal"])
    rejects("⑫ goals 空数组要拒(schema 的 minItems 1)", goals=[])
    for name in ("slug", "title", "category", "area", "description"):
        rejects("⑬ 缺必填字段 %s 要拒" % name, **{name: _DELETE})
    for name in ("division", "members", "board", "goals"):
        accepts("⑭ 可选字段 %s 缺席放行" % name, **{name: _DELETE})
    # `exposure` 是**已知加严**:schema 给它 `default: private`(可缺席),
    # 而类声明成必填。真数据里它恒在(applier 一直写它),所以加严与现实一致 ——
    # 而"缺席等于 private"是一条**只存在于 schema 默认值里的规则**,
    # 没有任何代码依赖它。让它显式,单向门(private→public)才守得住。
    rejects("⑭b exposure 缺席要拒(已知加严,理由见注释)", exposure=_DELETE)
    rejects("⑮ 未声明字段要拒(additionalProperties: false)", flavour="spicy")

    print("── 对账:反射出的 schema == 手写那份 ────────────────────────")
    with open(SCHEMA, encoding="utf-8") as stream:
        hand = json.load(stream)
    keys = ("type", "enum", "pattern", "minLength", "maxLength", "minItems",
            "maxItems", "uniqueItems", "items")
    # 类比手写 schema **严一档**的地方,每条都要有理由。
    KNOWN_TIGHTER = {
        # 手写只说 `type: string`;类要求非空 / 合 slug 形状。
        # 一个空 category 或带空格的 division 过得了那份 schema,过不了这里。
        "category": {"minLength"},
        "division": {"pattern"},
        # key field 额外带 minLength(nonempty)—— pattern 本身已经蕴含非空,
        # 两者不冲突,只是多说了一遍。
        "slug": {"minLength"},
    }

    def norm(fragment):
        out = {k: fragment[k] for k in keys if k in fragment}
        if "items" in out:
            out["items"] = norm(out["items"])
        if "enum" in out:
            out.pop("type", None)                 # enum 蕴含 type
        return out

    fields = dict(Project.__fields__)
    fields[Project.__key__] = Project.__key_field__
    for name, spec in sorted(fields.items()):
        if name not in hand["properties"]:
            chk("⑯ %s 在手写 schema 里没有(类多出来的?)" % name, False)
            continue
        mine, theirs = norm(reflect.of_field(spec)), norm(hand["properties"][name])
        # 引用字段反射出 enum(活闭集),手写那份只有 pattern —— **反射更严**,
        # 且那是它存在的理由(schema enum 挡住模型)。比 pattern 那部分即可。
        if "enum" in mine and "enum" not in theirs:
            mine.pop("enum")
            mine.setdefault("type", "string")
        extra = {k for k in set(mine) | set(theirs)
                 if mine.get(k) != theirs.get(k)} - KNOWN_TIGHTER.get(name, set())
        chk("⑯ %s 只在已知加严处不同" % name, not extra,
            {k: (mine.get(k), theirs.get(k)) for k in extra})

    chk("⑰ 字段集合一致", set(fields) == set(hand["properties"]),
        sorted(set(fields) ^ set(hand["properties"])))
    chk("⑱ 手写的 required 全是类的必填字段",
        all(n in fields for n in hand["required"]),
        [n for n in hand["required"] if n not in fields])

    print("── 删它还差什么 ────────────────────────────────────────────")
    validator = os.path.join(REPO, "project", "materialize", "model",
                             "validate_projects.py")
    with open(validator, encoding="utf-8") as stream:
        still_reads = "project.schema.json" in stream.read()
    chk("⑲ `validate_projects.py` 仍在读它 ⇒ 删 schema 是一次**行为替换**,"
        "要跟着把 S1-schema 那一档换成 `Project.check_all()`",
        still_reads and os.path.isfile(SCHEMA), (still_reads, os.path.isfile(SCHEMA)))

    print("\nproject schema coverage: %d 过 · %d 败" % (sum(OK), len(OK) - sum(OK)))
    return all(OK)


if __name__ == "__main__":
    sys.exit(0 if main() else 1)

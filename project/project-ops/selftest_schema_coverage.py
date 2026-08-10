#!/usr/bin/env python3
"""`project.schema.json` **已删**,本文件是它留下的那道闸(ADR 0103 · A-3 · G8)。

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

## 它删了之后这个文件还有什么用

对账那一半没了对账对象,**反证那一半仍然承重**:`Project` 的每条约束都有一个
违例守着。schema 走了以后,这些断言就是「那些约束还在不在」的唯一证据 ——
删一条 `maxlen` 不会有任何别的闸红。

**已删的那份 schema 的全文快照留在下面的 `HAND_SCHEMA` 里**,
对账继续跑:它现在证明的是「类没有偏离迁移那天的契约」。
真要放宽某条约束,就同时改这里 —— 那一步是有意的,应该看得见。
"""
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

from domain import schema as reflect                                  # noqa: E402
from project.model import Project                                     # noqa: E402

OK = []

# ── 已删的 `project/core/project.schema.json` 的约束快照 ──────────────────────
#
# 迁移那天(2026-08-10)它的原文,只留约束、去掉 description。
# 对账拿它当基准:证明的不再是"类跟得上 schema",而是**"类没有偏离迁移那天的契约"**。
# 要放宽某条约束就同时改这里 —— 那一步是有意的,应该看得见,而不是悄悄消失。
HAND_SCHEMA = {
    "required": [
        "slug",
        "title",
        "category",
        "area",
        "description"
    ],
    "properties": {
        "slug": {
            "type": "string",
            "pattern": "^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$"
        },
        "title": {
            "type": "string",
            "minLength": 1,
            "maxLength": 80
        },
        "category": {
            "type": "string"
        },
        "area": {
            "type": "string",
            "pattern": "^[a-z0-9](?:[a-z0-9._-]{0,30}[a-z0-9])?$"
        },
        "description": {
            "type": "string",
            "minLength": 1
        },
        "division": {
            "type": "string"
        },
        "exposure": {
            "type": "string",
            "enum": [
                "private",
                "public"
            ],
            "default": "private"
        },
        "members": {
            "type": "array",
            "maxItems": 200,
            "uniqueItems": True,
            "items": {
                "type": "string",
                "pattern": "^[a-z][a-z0-9-]{0,30}[a-z0-9]$"
            }
        },
        "board": {
            "type": "string",
            "pattern": "^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$"
        },
        "goals": {
            "type": "array",
            "minItems": 1,
            "items": {
                "type": "string",
                "pattern": "^[a-z0-9](?:[a-z0-9._-]{0,30}[a-z0-9])?$"
            }
        }
    }
}


def chk(label, cond, got=None):
    print(("  ✓ " if cond else "  ✗ ") + label + ("" if cond else "\n      got: %r" % (got,)))
    OK.append(bool(cond))


def base():
    return {"slug": "parity-probe", "title": "探针", "category": "lab",
            "area": "amplifier", "description": "一条合法的项目声明。",
            "division": None, "exposure": "private", "members": [],
            "status": "active", "board": None, "goals": None}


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
    # `status` 是**快照之后**加的(ADR 0106 的退场轴),所以它不在 HAND_SCHEMA 里。
    # 它的行为闸在 `selftest_lifecycle.py`;这里只守住它是必填、且值域是那三个。
    rejects("⑮b status 缺席要拒(回填过,不许再有说不清的中间态)", status=_DELETE)
    rejects("⑮c status 越出三态要拒", status="done")

    print("── 对账:反射出的 schema == 迁移那天的契约快照 ──────────────")
    hand = HAND_SCHEMA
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
        if name == "status":
            continue                                  # 见 ⑰:快照之后加的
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

    # `status` 在类里、不在快照里 —— 那是 ADR 0106 **有意**加的轴,不是漂移。
    chk("⑰ 字段集合只多出 ADR 0106 的 status",
        set(fields) - set(hand["properties"]) == {"status"}
        and not set(hand["properties"]) - set(fields),
        sorted(set(fields) ^ set(hand["properties"])))
    chk("⑱ 手写的 required 全是类的必填字段",
        all(n in fields for n in hand["required"]),
        [n for n in hand["required"] if n not in fields])

    print("── 旧路确实没了 ────────────────────────────────────────────")
    chk("⑲ `project/core/project.schema.json` 已删",
        not os.path.isfile(os.path.join(REPO, "project", "core", "project.schema.json")))
    validator = os.path.join(REPO, "project", "materialize", "model",
                             "validate_projects.py")
    with open(validator, encoding="utf-8") as stream:
        text = stream.read()
    chk("⑲ 校验器改用 `Project` 判形状,不再 jsonschema.validate 项目声明",
        "jsonschema.validate(rec" not in text and "_project_cls()" in text)

    print("\nproject schema coverage: %d 过 · %d 败" % (sum(OK), len(OK) - sum(OK)))
    return all(OK)


if __name__ == "__main__":
    sys.exit(0 if main() else 1)

#!/usr/bin/env python3
"""The gate left behind by the deleted `project.schema.json`.

    python3 project/project-ops/selftest_schema_coverage.py

Two directions:

  disproof   For each constraint, construct a violation and assert
             `Project.check()` catches it. Stronger than running existing data
             through, which proves only that current data is legal.
  reconcile  Compare the reflected schema against the hand-written one field by
             field and constraint by constraint. Disproof proves every constraint
             is present; reconciliation proves none was added. Without the second,
             one slip toward stricter silently rejects legal existing data, and
             that only shows up in production.

stdlib only; no `jsonschema` needed.

`HAND_SCHEMA` below is a snapshot of the deleted schema's full text, so
reconciliation keeps running: it now proves the class has not drifted from the
contract as of the migration. Relaxing a constraint means changing this too — a
deliberate step that should be visible.
"""
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

from domain import schema as reflect                                  # noqa: E402
from project.model import Project                                     # noqa: E402

OK = []

# ── Constraint snapshot of the deleted project.schema.json ──────────────────
#
# Its text as of the migration, constraints only, descriptions removed.
# Reconciliation uses it as the baseline, so what it proves is no longer "the class
# keeps up with the schema" but "the class has not drifted from the contract".
# Relaxing a constraint means changing this too — a deliberate, visible step.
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
            "status": "active", "board": None, "goals": None,
            # Central-store fields added after the hand-schema snapshot. Repo
            # declarations omit these and validate_projects' boundary adapter
            # supplies them; the Citizen contract itself still requires them.
            "context": Project.__fields__["context"].get_default(),
            "owner_ref": "principal://founder", "revision": 1,
            "created_at": "1970-01-01T00:00:00Z",
            "updated_at": "1970-01-01T00:00:00Z"}


def errors(**changes):
    row = {k: v for k, v in {**base(), **changes}.items() if v is not _DELETE}
    return Project._from_row(row).check_shape()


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
    # `exposure` is a known tightening: the schema gave it `default: private` and
    # allowed absence, while the class requires it. It is always present in real
    # data, so the tightening matches reality — and "absent means private" was a
    # rule that existed only in a schema default with no code depending on it.
    # Making it explicit is what lets the one-way door hold.
    rejects("⑭b exposure 缺席要拒(已知加严,理由见注释)", exposure=_DELETE)
    rejects("⑮ 未声明字段要拒(additionalProperties: false)", flavour="spicy")
    # `status` was added after the snapshot (the exit axis), so it is not in
    # HAND_SCHEMA. Its behavioural gate is `selftest_lifecycle.py`; this only holds
    # that it is required and takes one of those three values.
    rejects("⑮b status 缺席要拒(回填过,不许再有说不清的中间态)", status=_DELETE)
    rejects("⑮c status 越出三态要拒", status="done")

    print("── 对账:反射出的 schema == 迁移那天的契约快照 ──────────────")
    hand = HAND_SCHEMA
    keys = ("type", "enum", "pattern", "minLength", "maxLength", "minItems",
            "maxItems", "uniqueItems", "items")
    # Where the class is stricter than the hand-written schema; each needs a reason.
    KNOWN_TIGHTER = {
        # The hand-written schema says only `type: string`; the class requires
        # non-empty and slug shape. An empty category or a division with a space
        # passes that schema and fails here.
        "category": {"minLength"},
        "division": {"pattern"},
        # The key field also carries minLength; the pattern already implies
        # non-empty, so this only says it twice, without conflict.
        "slug": {"minLength"},
    }

    def norm(fragment):
        out = {k: fragment[k] for k in keys if k in fragment}
        if "items" in out:
            out["items"] = norm(out["items"])
        if "enum" in out:
            out.pop("type", None)                 # enum implies type
        return out

    fields = dict(Project.__fields__)
    fields[Project.__key__] = Project.__key_field__
    added_after_snapshot = {"status", "context", "components", "owner_ref",
                            "revision", "created_at", "updated_at"}
    for name, spec in sorted(fields.items()):
        if name in added_after_snapshot:
            continue                                  # added after the snapshot; see below
        if name not in hand["properties"]:
            chk("⑯ %s 在手写 schema 里没有(类多出来的?)" % name, False)
            continue
        mine, theirs = norm(reflect.of_field(spec)), norm(hand["properties"][name])
        # A reference field reflects into an enum (the live closed set) while the
        # hand-written one had only a pattern. Reflection is stricter, and that is
        # why it exists — the enum stops the model. Compare the pattern part only.
        if "enum" in mine and "enum" not in theirs:
            mine.pop("enum")
            mine.setdefault("type", "string")
        extra = {k for k in set(mine) | set(theirs)
                 if mine.get(k) != theirs.get(k)} - KNOWN_TIGHTER.get(name, set())
        chk("⑯ %s 只在已知加严处不同" % name, not extra,
            {k: (mine.get(k), theirs.get(k)) for k in extra})

    # Lifecycle, central-store custody, and the two declaration fields whose
    # shape is owned elsewhere (`context`, `components`) were deliberately added
    # after the deleted hand-written schema snapshot. Exact-set equality keeps a
    # future addition from disappearing into this exception.
    chk("⑰ 字段集合只多出已登记的 lifecycle/context/components/custody 字段",
        set(fields) - set(hand["properties"]) == added_after_snapshot
        and not set(hand["properties"]) - set(fields),
        sorted(set(fields) ^ set(hand["properties"])))
    chk("⑱ 手写的 required 全是类的必填字段",
        all(n in fields for n in hand["required"]),
        [n for n in hand["required"] if n not in fields])

    print("── 旧路确实没了 ────────────────────────────────────────────")
    chk("⑲ `project/core/project.schema.json` 已删",
        not os.path.isfile(os.path.join(REPO, "project", "core", "project.schema.json")))
    validator = os.path.join(REPO, "project", "project-ops", "validate_projects.py")
    with open(validator, encoding="utf-8") as stream:
        text = stream.read()
    chk("⑲ 校验器改用 `Project` 判形状,不再 jsonschema.validate 项目声明",
        "jsonschema.validate(rec" not in text and "_project_cls()" in text)

    print("\nproject schema coverage: %d 过 · %d 败" % (sum(OK), len(OK) - sum(OK)))
    return all(OK)


if __name__ == "__main__":
    sys.exit(0 if main() else 1)

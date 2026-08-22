#!/usr/bin/env python3
"""Coverage reconciliation between the team classes and `core/*.schema.json`.

    python3 team/team-ops/selftest_schema_coverage.py

This does not prove the schema can be deleted — it proves it still cannot.

goal went through the same gate: disproofs all pass, so the class is a superset of
the schema, so both hand-written JSON Schemas were deleted. team cannot make the
same move, and this file pins that conclusion as a machine assertion so the next
person does not delete it on the assumption that what worked for goal works here
too.

The class does now hold all eleven field-level constraints, since the base grew
`shape=` and `team/model.py` adopted it. But the schema still cannot be deleted,
for a different reason that was true from the start: `roster.yaml` has three
top-level keys — `bindings`, `defaults`, `team` — that are not citizens at all,
and `validate_roster.py` validates the whole document, not just entries.

This file has two uses: it is a regression that goes to zero the day the class
genuinely gains nested contracts, at which point it says so; and until then it is
the executable answer to "why does team still have a schema".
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

# (class, baseline row, violation coverage, the matching schema clause, whether
# the class catches it today)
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
        # Both directions must be flagged: missing a constraint the class should
        #   catch means the class's constraints broke; catching one it should not
        #   have missed means the base grew a nested contract and the schema should
        #   be re-evaluated for deletion.
        print("\n✗ 与记录不符,请重新评估 G8-2:")
        for label, expected, got in surprises:
            print("   %-46s 记录=%s 实测=%s" % (label, expected, got))
        return 1

    if missed:
        print("⇒ team/core/*.schema.json **不可删** —— 它是这 %d 类违例今天唯一的岗。" % missed)
        return 0

    # ── Entry-level coverage is complete; the real criterion is the document
    # envelope ────────────────────────────────────────────────────────────
    #
    # With `shape=` adopted, the class catches all eleven constraints and `missed`
    #   is zero — but the schema is still not deletable, for a reason that was true
    #   from the start and just was not visible then:
    #
    #   roster.yaml has four top-level keys, and the class covers exactly one:
    #       team · defaults · bindings · roles
    #                          ^^^^^^^^   ^^^^^ ← only this one is a citizen
    #
    #   `bindings` is a rule table — which selector gives which resources to which
    #   roles — and is not a citizen at all: not a "thing", a rule. `team` and
    #   `defaults` are the same.
    #
    #   The class and the schema are not superset/subset, they operate at two
    #   different granularities: the class governs what one Role/Resource looks
    #   like, the schema also governs what the whole document looks like.
    #   Entry-level coverage proves only the former.
    envelope = [k for k in _ROSTER_TOP_KEYS if k != "roles"]
    print("\n⇒ 条目级约束已全部由类接住,但 **schema 仍不可删**:")
    print("   `roster.yaml` 的 %s 三个顶层键没有类(bindings 是规则不是公民),"
          % "/".join(envelope))
    print("   `validate_roster.py` 用 jsonschema 校验的是**整份文档**,不是逐条。")
    print("   另:两份 schema 带 3156 字成文推理,类上一条 description 都没有(同 ADR 0108)。")
    return 0


if __name__ == "__main__":
    sys.exit(main())

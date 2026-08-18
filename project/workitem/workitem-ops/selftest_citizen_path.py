#!/usr/bin/env python3
"""Regression gate: nothing may write `WorkItemStore` directly, bypassing the citizen.

    python3 project/workitem/workitem-ops/selftest_citizen_path.py

Every write goes through the citizen, so `EXPECTED` is empty and must stay
empty. This is asserted rather than written down because a conclusion in a doc
never expires: the next person adds one convenient `store.replace` and nothing
objects. Here it turns red on the spot.

stdlib only.
"""
import ast
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
WORK = os.path.join(REPO, "brain-mcp", "domains", "work")

# Methods that still write `WorkItemStore` directly, and why each is allowed.
# Must stay empty; adding an entry needs a reason, not a shrug.
EXPECTED = {
    ("workitem_citizen_store.py", "put_row"):
        "✅ 这是公民的落点本身 —— `InjectedStore` 契约的实现,不算绕过",
    # Runtime state is genuinely runtime, but *writing* it still goes through the
    # citizen: what separates is who decides from who persists. `bind_root` still
    # decides bound vs failed; only the write moved to `manager.bind_runtime`.
}

OK = []


def chk(label, cond, got=None):
    print(("  ✓ " if cond else "  ✗ ") + label + ("" if cond else "\n      got: %r" % (got,)))
    OK.append(bool(cond))


def _direct_writers(filename):
    """Which functions in this file call `store.create` / `store.replace` directly."""
    path = os.path.join(WORK, filename)
    tree = ast.parse(open(path, encoding="utf-8").read(), filename=path)
    found = set()
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for inner in ast.walk(node):
            if (isinstance(inner, ast.Call) and isinstance(inner.func, ast.Attribute)
                    and inner.func.attr in ("create", "replace")
                    and isinstance(inner.func.value, ast.Attribute)
                    and inner.func.value.attr == "store"):
                found.add(node.name)
    return found


def main():
    print("── 直写 WorkItemStore 的路径清点 ────────────────────────────")
    actual = set()
    for filename in sorted(os.listdir(WORK)):
        if filename.endswith(".py"):
            actual |= {(filename, name) for name in _direct_writers(filename)}

    for key in sorted(actual | set(EXPECTED)):
        where = "%s::%s" % key
        if key in actual and key in EXPECTED:
            print("  · %-46s %s" % (where, EXPECTED[key]))
        elif key in actual:
            chk("%s 是**新出现**的直写路径 —— 要么搬进公民,要么在 EXPECTED 里写明理由"
                % where, False)
        else:
            chk("%s 已经不再直写了 —— 从 EXPECTED 里删掉这一行" % where, False)

    chk("清单与实际一致(有出入必须改清单,不许改断言)", actual == set(EXPECTED),
        sorted(actual ^ set(EXPECTED)))

    # `workitem.schema.json` stays even though no direct-write path needs it any
    # more, for two other reasons: it is the source of
    # `project/workitem/api.py::validation_errors()`, this domain's public validation
    # surface used by readers too; and it carries the written reasoning behind ten
    # constraints, which the class fields do not have and generating a schema from
    # the class would erase. Class-vs-schema drift is pinned field by field in
    # `selftest_model.py` instead.
    remaining = {k for k in actual if k[0] != "workitem_citizen_store.py"}
    schema = os.path.join(REPO, "project", "workitem", "core", "workitem.schema.json")
    chk("★ 非公民写路径恒为零(ADR 0103 G8 已收尾;新增直写在这里当场红)",
        not remaining, sorted(remaining))
    chk("`workitem.schema.json` 留着 —— 它是公共校验面的来源 + 成文推理的载体"
        "(ADR 0108),不是遗留", os.path.isfile(schema), schema)

    print("\nworkitem citizen-path selftest: %d 过 · %d 败" % (sum(OK), len(OK) - sum(OK)))
    return all(OK)


if __name__ == "__main__":
    sys.exit(0 if main() else 1)

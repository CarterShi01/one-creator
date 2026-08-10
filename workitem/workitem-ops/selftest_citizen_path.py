#!/usr/bin/env python3
"""**还有谁绕过公民直写 store**(ADR 0103 · A3 · G8 的活账本)。

    python3 workitem/workitem-ops/selftest_citizen_path.py

## 它回答的问题

`workitem/core/workitem.schema.json` 能不能删?

删它的前置有两条,**只有第一条过了**:

  ① 类接得住 schema 的每条约束  ✅ 已证(`selftest_model.py` 的 93 条构造式反证
     + 24 条 schema 逐条对账;20/22 字段完全一致,2 处已知加严带理由)
  ② **每一条写都经过公民**    ❌ 还没有 —— 仍有直写 `WorkItemStore` 的路径,
     而对那些路径来说,`WorkItemStore._validate()`(读这份 schema)是**唯一**的闸

⚠️ **注意这与 lane-b 对 team 的结论不是一回事。** 那边的判据是"类表达不了嵌套对象"
(019 §1),而那个前提在 `93f78aa2` 之后已不成立(见交接槽 020)——
`shape=` 就是为这个长的。workitem 的阻塞在**写路径**,不在**表达力**。
两种阻塞的解法完全不同:一个是补声明,一个是搬实现。

## 为什么写成断言而不是写进文档

这份清单**会自己失效**:每搬走一条,它就短一行;搬完最后一条,
本文件的 `EXPECTED` 变空,而那时它会主动说「可以删 schema 了」。
写进文档的结论不会自己过期,而这正是"下一个人凭印象顺手删掉"的土壤
(lane-b 的 `team/team-ops/selftest_schema_coverage.py` 同款思路)。

依赖面:stdlib。
"""
import ast
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WORK = os.path.join(REPO, "brain-mcp", "domains", "work")

# 直写 `WorkItemStore` 的方法 → 为什么它今天还在这里。
# **搬走一条就删一行**;全空了就该删 schema 并删掉本文件。
EXPECTED = {
    ("workitem_citizen_store.py", "put_row"):
        "✅ 这是公民的落点本身 —— `InjectedStore` 契约的实现,不算绕过",
    ("workitem_service.py", "create"):
        "被 `create_with_root` 用,而后者仍是 `usecases/plan_work.py` 的入口",
    ("workitem_service.py", "update"):
        "工具面已改走 manager;方法本身还在,`selftest_workitem_service` 仍在测它",
    ("workitem_service.py", "append_ledger"):
        "同上,`selftest_ledger` 仍在测它",
    ("workitem_service.py", "ack_ledger"):
        "同上",
    ("workitem_service.py", "record_planner"):
        "⚠️ **不是重复实现** —— 溯源由落卡路径写,不由人 patch,故刻意不在 UPDATE_FIELDS。"
        "要迁它得先决定它算哪种写(它像 `@amend` 但改的是标量字段)",
    ("workitem_service.py", "_replace_runtime"):
        "⚠️ **不是重复实现** —— `bind_root` 写执行绑定,那是**运行期状态**不是声明。"
        "`runtime` 在类里是 server_managed,工具永远碰不到它;写它的只该是绑定过程本身",
    ("workitem_operations.py", "accept"):
        "只剩 `workitem_service.accept` 转调它;两者一起随 G8 走",
    ("workitem_operations.py", "cancel"):
        "同上",
}

OK = []


def chk(label, cond, got=None):
    print(("  ✓ " if cond else "  ✗ ") + label + ("" if cond else "\n      got: %r" % (got,)))
    OK.append(bool(cond))


def _direct_writers(filename):
    """在这个文件里,哪些函数/方法直接调了 `store.create` / `store.replace`。"""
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

    print("── schema 能不能删 ─────────────────────────────────────────")
    remaining = {k for k in actual if k[0] != "workitem_citizen_store.py"}
    schema = os.path.join(REPO, "workitem", "core", "workitem.schema.json")
    if remaining:
        chk("还有 %d 条非公民写路径 ⇒ `workitem.schema.json` **必须留着**"
            "(它是那些路径唯一的闸)" % len(remaining), os.path.isfile(schema), schema)
    else:
        chk("★ 全部写都经公民了 —— 删 `workitem.schema.json` 的两条前置都过了,"
            "去走 G8 并删掉本文件", not os.path.isfile(schema),
            "schema 还在,而已经没有任何非公民写路径了")

    print("\nworkitem citizen-path selftest: %d 过 · %d 败" % (sum(OK), len(OK) - sum(OK)))
    return all(OK)


if __name__ == "__main__":
    sys.exit(0 if main() else 1)

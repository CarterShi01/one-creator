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

这份清单**会自己失效**:每搬走一条,它就短一行。
2026-08-11 搬完最后一条(`_replace_runtime`),`EXPECTED` 已空。

**空了之后它没有退休,而是转岗**:从「还剩谁没搬」的活账本,
变成「直写路径恒为零」的**回归闸** —— 哪天有人图省事再写一条
`store.replace`,这里当场红。写进文档的结论不会自己过期,
而这正是"下一个人凭印象顺手加回来"的土壤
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
    # 2026-08-10 · G8:`workitem_service.create` 已删。`create_with_root` →
    # `workitem_operations.open_with_root` 现在是纯委派到 `workitem_create`。
    # 2026-08-10 · G8:`append_ledger` / `ack_ledger` 已删 —— 门面
    # `workitem_ledger` 经 `invoke_citizen` 走 `ledger_append`/`ledger_ack`。
    # 2026-08-11 · G8:`record_planner` 已迁。「它算哪种写」的答案是
    # `@write(fields=(), injected=("planner_ref",))` —— 没有业务字段可改,
    # 标量经 `server=` 落(它是 server_managed + write_locked)。
    # 2026-08-11 · G8:`_replace_runtime` 已迁 —— 继任者
    # `workitem.manager.bind_runtime`(@write · fields=() · injected=三格 · CAS)。
    # 「运行期状态不是声明」的说法只对了一半:**状态**确实是运行期的,
    # 但**写它这件事**仍该经公民 —— 分开的是「谁决定」与「谁落盘」:
    # `bind_root` 照旧决定写 bound 还是写 failed,saga 控制流一个字没改。
    # 2026-08-10 · G8:`workitem_operations.{accept,cancel}` 与转调它们的
    # `workitem_service.{accept,cancel}` 一并删除。继任者
    # `workitem.manager.workitem_{accept,cancel}`(@transition)。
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

    # ── 迁移完成之后:本文件从「活账本」转为「常驻闸」──────────────────────
    #
    # 2026-08-11:G8 收尾,`EXPECTED` 空了。原来这里写着「空了就去删 schema
    # 并删掉本文件」—— **那半条判断是错的**,裁决见 ADR 0108。
    #
    # 简述:`workitem.schema.json` 当初留着的理由确实是「它是那些直写路径唯一的闸」,
    # 那个理由现在没了。但它还有两个**当时没算进去**的角色:
    #   ① 它是 `workitem/api.py::validation_errors()` 的来源 —— 那是本域的
    #      **公共校验面**(`public_read_boundary`),读侧也在用,不只是写侧的闸
    #   ② 它带着 10 条共 3425 字的**成文推理**(`autonomy` 那条 1067 字),
    #      而类上 22 个字段**一条 description 都没有**。从类生成 schema
    #      会把这些字全部抹掉
    # 而「类与 schema 会漂」这个风险已经由 `selftest_model.py` ⑱⑲⑳ 逐字段钉死。
    #
    # ⇒ 所以本文件留下,职责换成**回归闸**:直写路径必须**恒为零**。
    #   它不再自我终结 —— 一条新的直写溜进来,这里当场红。
    remaining = {k for k in actual if k[0] != "workitem_citizen_store.py"}
    schema = os.path.join(REPO, "workitem", "core", "workitem.schema.json")
    chk("★ 非公民写路径恒为零(ADR 0103 G8 已收尾;新增直写在这里当场红)",
        not remaining, sorted(remaining))
    chk("`workitem.schema.json` 留着 —— 它是公共校验面的来源 + 成文推理的载体"
        "(ADR 0108),不是遗留", os.path.isfile(schema), schema)

    print("\nworkitem citizen-path selftest: %d 过 · %d 败" % (sum(OK), len(OK) - sum(OK)))
    return all(OK)


if __name__ == "__main__":
    sys.exit(0 if main() else 1)

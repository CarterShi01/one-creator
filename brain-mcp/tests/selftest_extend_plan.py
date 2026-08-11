#!/usr/bin/env python3
"""`extend_plan` 的依赖边方向 —— 追加拆卡到底连成了什么图。

**为什么要单独一个文件:** `extend_plan`(使用分层 W1 的追加路径)此前**全仓零测试覆盖**
—— 全文只有 `plan_tools.py` 自己引用它。而它修的恰恰是一个"静默失败"(第一次 plan 之后
root 从 triage→todo,`decompose_task` 硬拒非 triage,再 plan 一张卡都落不上去且不报错),
所以它自己一旦坏掉,坏法也是静默的。

**它曾经坏在哪(2026-08-05 实测复现):** 追加路径写的是

    parents = [by_index[p] for p in child["parents"]] or [root_id]

而 `kb.create_task(parents=…)` 的原生语义是「**本卡依赖这些卡**」(无 parents 才 ready)。
写成 `[root_id]` = 让新卡**倒过来等 root**,而 root 又在等它原来的子卡:

    · 新卡永远停在 todo,一次都不会被 dispatcher 促起来;
    · root **根本不等新卡** —— 它的子卡干完就 ready,orchestrator 会提前判整件活完成。

原生 `decompose_triage_task` 的做法正相反(`kanban_db.py:4487`「link the ROOT task as a
child of every leaf child」):**root 是每张子卡的下游**。本测试把这个方向钉死。

⚠️ **需要 vendor**(`kb.decompose_triage_task` / `create_task` / `recompute_ready` 都是原生),
不 mock —— 本测试的全部价值就在于验证**原生**图语义下的实际状态。

Run:  OC_HERMES_SRC=$(pwd)/vendor/hermes-agent PYTHONPATH=brain-mcp \\
      python3 brain-mcp/tests/selftest_extend_plan.py
"""
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))          # tests/ → brain-mcp 根
import _paths  # noqa: F401,E402
os.environ.setdefault("OC_HERMES_SRC",
                      os.path.join(HERE, "..", "..", "vendor", "hermes-agent"))
if os.environ["OC_HERMES_SRC"] not in sys.path:
    sys.path.insert(0, os.environ["OC_HERMES_SRC"])

import execution_adapter as ADAPTER  # noqa: E402
import plan_tools as PT        # noqa: E402
from hermes_cli import kanban_db as kb  # noqa: E402

# ⚠️ 2026-08-11(ADR 0112):连接从 `kanban_tools._open` 换成 `execution_adapter.open_connection`。
#
# `kanban_tools` 已退成 Backlog + `oc.db` 的纯门面,`_open` 随 Hermes 实现一起删了。
# **但 `plan_tools` 还没迁** —— 它至今直调 `kb.decompose_triage_task` / `create_task` /
# `link_tasks` / `recompute_ready`,写的是 Hermes 的 `kanban.db`。本文件测的是它,
# 所以夹具**必须**仍是 Hermes,不能跟着门面换。
#
# 这不是本测试的取舍,是**生产上一个仍然开着的口子**:`workitem_service.bind_root` 建的
# root 卡在 Backlog,而 `plan_for_root` 拿那个 id 去 Hermes 库里 `get_task` —— 查不到。
# 见 docs/TODO.md「plan_tools 仍在 Hermes 上」。等它迁完,本文件跟着迁,
# `execution_adapter` 与 `hermes_native.kb()` 才能真的删掉。
_open = lambda board, db_path: ADAPTER.open_connection(  # noqa: E731
    board=board, db_path=db_path, kb_module=kb)

results = []


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


def _links(db):
    """`{(parent, child)}` —— 语义是 child **依赖** parent。"""
    with _open(None, db) as conn:
        return {(r["parent_id"], r["child_id"])
                for r in conn.execute("SELECT parent_id, child_id FROM task_links").fetchall()}


def _status(db, tid):
    with _open(None, db) as conn:
        t = kb.get_task(conn, tid)
        return str(getattr(t, "status", "") or "")


def main():
    tmp = tempfile.mkdtemp()
    db = os.path.join(tmp, "board.db")
    try:
        # 首次拆:root(triage) + 一张子卡 A
        with _open(None, db) as conn:
            root = kb.create_task(conn, title="ROOT", assignee="dev", triage=True)
            kids = kb.decompose_triage_task(conn, root, root_assignee="dev",
                                            children=[{"title": "A", "assignee": "dev"}])
        a = (kids or [None])[0]
        check("首次拆卡成功且 root 转 todo", bool(a) and _status(db, root) == "todo",
              f"root={root} A={a} status={_status(db, root)}")
        check("原生方向:root 依赖子卡 A", (a, root) in _links(db))

        # 追加:一张没有兄弟依赖的新卡 B
        res = PT.extend_plan([{"title": "B", "assignee": "dev"}],
                             board=None, root_id=root, db_path=db)
        check("追加不报错", not res.get("error"), str(res.get("error")))
        staged = res.get("staged") or []
        check("追加落了 1 张卡", len(staged) == 1, str(staged))
        b = staged[0]["id"] if staged else None

        links = _links(db)
        # ★ 核心两条断言 —— 方向反了的话这两条一条都不成立
        check("新卡**不**依赖 root(它没有兄弟依赖,应当立刻可干)",
              (root, b) not in links, f"links={sorted(links)}")
        check("root **依赖**新卡(这件活要等它才谈整体验收)",
              (b, root) in links, f"links={sorted(links)}")
        check("新卡进 ready(而不是永远卡在 todo)",
              staged and staged[0]["status"] == "ready",
              f"status={staged[0]['status'] if staged else '?'}")
        check("root 仍未 ready(它在等 A 和 B)", _status(db, root) == "todo",
              f"root status={_status(db, root)}")

        # 追加带兄弟依赖:C ← D(D 依赖 C);root 应当同时依赖两张
        res2 = PT.extend_plan(
            [{"title": "C", "assignee": "dev"},
             {"title": "D", "assignee": "dev", "depends_on": [0]}],
            board=None, root_id=root, db_path=db)
        check("带兄弟依赖的追加不报错", not res2.get("error"), str(res2.get("error")))
        by_title = {s["title"]: s for s in (res2.get("staged") or [])}
        c, d = by_title.get("C", {}).get("id"), by_title.get("D", {}).get("id")
        links2 = _links(db)
        check("兄弟依赖方向正确:D 依赖 C", (c, d) in links2, f"C={c} D={d}")
        check("root 依赖 C 与 D 两张", (c, root) in links2 and (d, root) in links2)
        check("无依赖的 C 是 ready、被依赖挡住的 D 是 todo",
              by_title.get("C", {}).get("status") == "ready"
              and by_title.get("D", {}).get("status") == "todo",
              f"C={by_title.get('C')} D={by_title.get('D')}")

        # 终态 root 明确报错,不静默无操作
        with _open(None, db) as conn:
            conn.execute("UPDATE tasks SET status='done' WHERE id=?", (root,))
            conn.commit()
        res3 = PT.extend_plan([{"title": "E"}], board=None, root_id=root, db_path=db)
        check("终态 root 追加 → 明确报错(不是静默无操作)",
              bool(res3.get("error")) and "终态" in str(res3.get("error")),
              str(res3.get("error")))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    bad = results.count(False)
    print(f"\nselftest_extend_plan: {results.count(True)} 过 · {bad} 败")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

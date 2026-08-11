"""selftest_kanban_facade — 卡语义 facade 与 `kanban_tools` 的签名/语义对齐(S4)。

两件事:

  ① **签名逐字对齐** —— 靠源码解析比对,不靠人眼。`kanban_tools` 在裸 host 上
     import 不了(需 hermes_cli),所以用 `ast` 读它的签名,不 import 它。
     这也是本测试能在没有 Hermes 的机器上跑的原因。
  ② **语义正确** —— 状态映射、ready 由 DAG 算、unknown 不兜进 ready、
     板名形状、以及两个**刻意不实现**的函数确实抛。
"""
import ast
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import _paths  # noqa: F401,E402

import backlog_backend as B  # noqa: E402
import kanban_backlog_facade as F  # noqa: E402

results = []
CARD_SEMANTICS = ["board_known", "known_boards", "list_ready", "list_cards",
                  "list_cards_by_status", "boards", "get", "comment", "comments_since",
                  "comments_of", "blocked_cards", "create", "subgraph", "graph_roots",
                  "list_for_roles", "board_activity", "reassign", "set_priority"]


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌"), name, (" — " + str(detail)) if detail else "")


def _sigs(path):
    tree = ast.parse(open(path, encoding="utf-8").read())
    out = {}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and not node.name.startswith("_"):
            a = node.args
            out[node.name] = [x.arg for x in a.posonlyargs + a.args + a.kwonlyargs]
    return out


def main():
    root = os.path.dirname(HERE)
    upstream = _sigs(os.path.join(root, "domains", "execution", "kanban_tools.py"))
    mine = _sigs(os.path.join(root, "domains", "execution", "kanban_backlog_facade.py"))

    # ── ① 签名对齐 ─────────────────────────────────────────────────────────
    missing = [f for f in CARD_SEMANTICS if f not in mine]
    check("[①] 卡语义 18 个函数全部实现", not missing, missing)
    bad = {f: (upstream.get(f), mine.get(f)) for f in CARD_SEMANTICS
           if f in upstream and f in mine and upstream[f] != mine[f]}
    check("[①] ★ 参数名与顺序与 kanban_tools **逐字一致**(切换才能只改一行 import)",
          not bad, bad)
    check("[①] 不多暴露 run 语义函数(那 9 个归 oc.db,不该出现在卡语义后端)",
          not ({"signal", "check_run", "active_runs", "closed_runs", "emit_event",
                "events_since", "events_after", "read_signal"} & set(mine)))

    # ── ② 语义 ─────────────────────────────────────────────────────────────
    check("[②] board 形状错就抛,不猜默认 project",
          _raises(lambda: F.get("T-1", board="没有斜杠")))
    check("[②] board_known 对坏板名返回 False(不抛)", F.board_known("坏") is False)
    check("[②] ★ comment 明确不实现(已被四条边取代)",
          _raises(lambda: F.comment("T-1", "x", board="a/wi_b"), NotImplementedError))
    check("[②] ★ comments_since 明确不实现(是 run 语义的 reconcile 游标)",
          _raises(lambda: F.comments_since(0, board="a/wi_b"), NotImplementedError))
    check("[②] 状态映射表不含 ready(它是算的,不是存的)", "ready" not in F._STATUS.values())
    check("[②] ★ ready 映回 Backlog 是 To Do(存一个 Ready 会让存的和算的打架)",
          F._OC_TO_BACKLOG["ready"] == "To Do")

    if not B.binary():
        print("⏭  跳过落盘段 — 无 backlog 二进制")
        return done()

    tmp = tempfile.mkdtemp(prefix="oc-facade-")
    os.environ["OC_MEMORY_ROOT"] = tmp

    # ★ 2026-08-11:先接 **memory 空间位置端口**。`backlog_backend` 不再
    #   `import memory_space`(结构不变量 2:域之间不互相 import,跨域只经 ref),
    #   位置查询改成注入的。本文件不经 `app/wiring.py`,所以自己接一份 ——
    #   接的实现与线上逐字相同(`memory_space` 的那三个),只是接线动作自己做。
    import memory_space                                        # noqa: PLC0415
    B.register_memory_space(projects=memory_space.projects,
                            units=memory_space.units,
                            unit_dir=memory_space.unit_dir)

    P, U = "proj", "wi_facade"
    board = "%s/%s" % (P, U)
    r = B.init_unit(P, U)
    check("[②] init 写入 OC 状态集(Triage/Blocked 可用)", r.get("ok"), r)

    g = B.create_graph(P, U, [{"title": "A"}, {"title": "B", "depends_on": [0]},
                              {"title": "C", "depends_on": [1]}])
    a, b, c = g["ids"]
    check("[②] ★ ready 由 DAG 算:只有无未完成依赖的 A 是 ready",
          [x["id"] for x in F.list_ready(board=board)] == [a],
          [(x["id"], x["status"]) for x in F.list_cards(board=board)])

    F.set_status(a, "done", board=board)
    check("[②] A done 之后 B 变 ready(算出来的,不是存出来的)",
          [x["id"] for x in F.list_ready(board=board)] == [b])

    F.set_status(b, "blocked", board=board)
    check("[②] Blocked 状态可落盘并读回", F.get(b, board=board)["status"] == "blocked")
    F.set_status(c, "triage", board=board)
    check("[②] Triage 状态可落盘并读回", F.get(c, board=board)["status"] == "triage")

    buckets = F.list_cards_by_status(board=board)
    check("[②] 分桶与闭集一致", buckets["done"] and buckets["blocked"] and buckets["triage"],
          {k: len(v) for k, v in buckets.items()})

    check("[②] subgraph 拿到 C 的依赖闭包(C→B→A)",
          {x["id"] for x in F.subgraph(c, board=board)} == {a, b, c})
    check("[②] graph_roots 是 sink(C 没被任何卡依赖)",
          [x["id"] for x in F.graph_roots(board=board)] == [c])
    check("[②] known_boards 扫得到本 unit", board in F.known_boards())
    act = F.board_activity(board=board)
    check("[②] board_activity 给出最后活动时间", act["last_activity_at"] is not None)

    # 未知状态不兜进 ready —— 手工写一张状态非法的卡
    with open(os.path.join(B.tasks_dir(P, U), "task-99 - 脏卡.md"), "w", encoding="utf-8") as fh:
        fh.write("---\nid: TASK-99\ntitle: 脏卡\nstatus: 天外来客\ndependencies: []\n---\n")
    dirty = [x for x in F.list_cards(board=board) if x["id"] == "TASK-99"]
    check("[②] ★ 认不出的状态 → unknown,**绝不兜进 ready**",
          dirty and dirty[0]["status"] == "unknown", dirty)

    shutil.rmtree(tmp, ignore_errors=True)
    done()


def _raises(fn, kind=Exception):
    try:
        fn()
        return False
    except kind:
        return True
    except Exception:  # noqa: BLE001
        return False


def done():
    ok, n = sum(results), len(results)
    print(f"\n== {ok}/{n} checks passed ==")
    if ok != n:
        sys.exit(1)
    print("✅ facade 与 kanban_tools 签名逐字一致,状态语义正确(ready 由 DAG 算、"
          "unknown 不兜底、run 语义不越界)。切换 = 一行 import。")


if __name__ == "__main__":
    main()

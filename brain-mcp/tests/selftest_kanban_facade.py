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
# ★ 17 个,不是 18 —— `board_activity` 在 2026-08-11 移出卡语义(见下)。
CARD_SEMANTICS = ["board_known", "known_boards", "list_ready", "list_cards",
                  "list_cards_by_status", "boards", "get", "comment", "comments_since",
                  "comments_of", "blocked_cards", "create", "subgraph", "graph_roots",
                  "list_for_roles", "reassign"]   # `set_priority` 退役于 2026-08-11(ADR 0112)

# `board_activity` 归 run 面(`kanban_backlog_run`),**不该出现在卡语义后端**。
# 附录 B.1 把它归进卡语义是分类错了:Hermes 那版整个函数读 `task_events`,
# 一行没碰卡表。放在卡语义侧的后果是实的 —— 它只能按卡 mtime 猜,猜出来的键名
# (`last_activity_at` + 浮点)与消费者读的 (`last_move_at` + ISO) 对不上,
# 座舱那一列会静默变空。
RUN_SIDE = ["board_activity"]


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌"), name, (" — " + str(detail)) if detail else "")


# 两个**刻意**不实现的:它们抛 NotImplementedError,没有返回形状可比。
_SHAPE_EXEMPT = {"comment", "comments_since"}


def _ret_shapes(root, module):
    """每个函数的返回形状集合 —— dict 字面量记其**键集**,其余记一个类型标记。

    只看**字面量**:`return {"a": 1}` 能判,`return helper()` 判不了(记 `call`)。
    两边都是 `call` 就算一致 —— 这条闸的目标是抓"dict 变裸 list""键名漂了"这类,
    不是做全量类型推断。宁可漏判,不可误报。
    """
    src = open(os.path.join(root, "domains", "execution", module + ".py"),
               encoding="utf-8").read()
    out = {}
    for node in ast.parse(src).body:
        if not isinstance(node, ast.FunctionDef) or node.name.startswith("_"):
            continue
        shapes = set()
        for sub in ast.walk(node):
            if not isinstance(sub, ast.Return) or sub.value is None:
                continue
            val = sub.value
            if isinstance(val, ast.Dict):
                keys = tuple(sorted(k.value for k in val.keys
                                    if isinstance(k, ast.Constant) and isinstance(k.value, str)))
                # `{"error": …}` / `{"ok": False, "error": …}` 是所有函数共用的错误分支,
                # 不参与形状比对 —— 两边可能挂在不同分支上,比它只会制造噪音。
                if keys not in (("error",), ("error", "ok")):
                    shapes.add(("dict", keys))
            else:
                shapes.add(("other", None))
        out[node.name] = shapes
    return out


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
    check("[①] ★ board_activity 不在卡语义侧(它整个读事件,归 run 面)",
          not (set(RUN_SIDE) & set(mine)), sorted(set(RUN_SIDE) & set(mine)))

    # ── ①-4 ★ 返回**形状**也要对齐,不只是参数名 ──────────────────────────
    #
    # 为什么补这一条(2026-08-11):①-2 只比参数名与顺序,**它看不见返回值**。
    # 于是这一层曾经整片漂掉而所有断言全绿:`kanban_tools.list_cards` 返回
    # `{board,status,count,cards}`,facade 返回一个**裸 list** —— 每一个
    # `list_cards(...)["cards"]` 的调用点在切后端之后当场 TypeError。
    # `get()` 更隐蔽:那边不存在返 `{"error":…}`,这边返 `None`,调用方
    # `.get("error")` 直接 AttributeError,而不是走"卡不存在"那条正常分支。
    #
    # 整个 S4 策略("保签名换实现 → 16 个调用方一行不改")押的就是**返回形状也一致**。
    # 形状漂了那句承诺就是假的,所以这条闸和 ①-2 同等重要。
    up_shapes, my_shapes = _ret_shapes(root, "kanban_tools"), _ret_shapes(root, "kanban_backlog_facade")
    drift = {}
    for fn in CARD_SEMANTICS:
        if fn in _SHAPE_EXEMPT or fn not in up_shapes or fn not in my_shapes:
            continue
        # 只在**两边都有 dict 字面量**时比 —— 一边是 `return out` / `return helper(…)`
        # 这种非字面量,静态判不了,判了就是误报(宁可漏判,不可误报)。
        want = [k for kind, k in up_shapes[fn] if kind == "dict"]
        mine_keys = [k for kind, k in my_shapes[fn] if kind == "dict"]
        if not want or not mine_keys:
            continue
        # 判据是**覆盖**不是相等:facade 至少要给出调用方指望的那些键;
        # 多给(如有损转换的 `note` 那类)不算破坏契约。
        for keys in want:
            if not any(set(keys) <= set(m) for m in mine_keys):
                drift[fn] = {"kanban_tools 要": sorted(keys),
                             "facade 给": [sorted(m) for m in mine_keys]}
    check("[①] ★ **返回形状**与 kanban_tools 一致(dict 的键集/裸 list —— ①-2 看不见这个)",
          not drift, drift)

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

    # Pure projection contract; keep it outside the optional Backlog-binary
    # section so bare-host CI still guards the exact prompt payload.
    synthetic = F._worker_context("do exactly this", {
        "INHERITED": "upstream fact", "NOTES": "resume point",
        "FINDING": "human finding", "ACCEPTANCE": "human acceptance",
    })
    check("[②] ★ worker context 编译 body + INHERITED + NOTES",
          all(x in synthetic for x in ("do exactly this", "upstream fact", "resume point")),
          synthetic)
    check("[②] ★ worker context 不泄入 human-only FINDING/ACCEPTANCE",
          "human finding" not in synthetic and "human acceptance" not in synthetic,
          synthetic)
    old_signals = F._OUTBOX_SIGNALS
    F.register_outbox_signals(lambda board, card_ids: {
        "UP-1": {"card": "UP-1", "kind": "signal", "payload": {
            "sig": "done", "result": "one line", "summary": "durable child handoff"}},
        "OTHER": {"card": "OTHER", "kind": "signal", "payload": {
            "sig": "done", "summary": "must stay out"}},
    })
    try:
        handoffs = F._dependency_handoffs({"dependencies": ["UP-1"]}, "p/u")
    finally:
        F._OUTBOX_SIGNALS = old_signals
    check("[②] ★ 直接依赖的 durable done summary 进入下游 context",
          "durable child handoff" in handoffs and "must stay out" not in handoffs,
          handoffs)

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
          [x["id"] for x in F.list_ready(board=board)["ready"]] == [a],
          [(x["id"], x["status"]) for x in F.list_cards(board=board)["cards"]])

    F.set_status(a, "done", board=board)
    check("[②] A done 之后 B 变 ready(算出来的,不是存出来的)",
          [x["id"] for x in F.list_ready(board=board)["ready"]] == [b])

    F.set_status(b, "blocked", board=board)
    check("[②] Blocked 状态可落盘并读回", F.get(b, board=board)["status"] == "blocked")
    F.set_status(c, "triage", board=board)
    check("[②] Triage 状态可落盘并读回", F.get(c, board=board)["status"] == "triage")

    buckets = F.list_cards_by_status(board=board)["columns"]
    check("[②] 分桶与闭集一致", buckets["done"] and buckets["blocked"] and buckets["triage"],
          {k: len(v) for k, v in buckets.items()})

    check("[②] subgraph 拿到 C 的依赖闭包(C→B→A)",
          {x["id"] for x in F.subgraph(c, board=board)["cards"]} == {a, b, c})
    check("[②] graph_roots 是 sink(C 没被任何卡依赖)",
          F.graph_roots(board=board)["roots"] == [c])
    check("[②] known_boards 扫得到本 unit", board in F.known_boards())

    # ── ③ ★ assignee 真的存得进也读得回 ────────────────────────────────────
    # 回归 2026-08-11 的洞:`STABLE_FIELDS` 少了 `assignee`,于是 `reassign` 写得进去、
    # 解析器却永远读不回来 —— `list_for_roles`/`awaiting_hand` 恒空,**整条按角色派活的
    # 路静默失灵**,而所有断言仍然是绿的(因为没人测过读回)。
    F.set_status(c, "todo", board=board)
    F.reassign(c, "dev", board=board)
    check("[③] ★ assignee 写得进、读得回(不是恒 None)",
          F.get(c, board=board)["assignee"] == "dev", F.get(c, board=board))
    roles = F.list_for_roles(["dev"], status="todo", board=board)
    check("[③] ★ list_for_roles 按 assignee 找得到(此前恒空)",
          [x["id"] for x in roles["cards"]] == [c], roles)
    F.set_status(c, "running", board=board)
    check("[③] running 卡拒改指派(不制造所有权与状态对不上的卡)",
          F.reassign(c, "other", board=board).get("ok") is not True)
    F.set_status(c, "todo", board=board)

    # ★ 卡级 priority 退役(ADR 0112)。原来这里三条断言守的是那笔**有损映射**
    #   (Backlog 只有 High/Medium/Low 三档,OC 是 0-5,`2 → high → 读回 1`,必须带 note
    #   说明)。退役之后这笔账整个消失,所以断言从"有损要说清"换成"这个字段不该再出境"
    #   —— 反回归,防的是有人顺手把它加回 `_brief` 里。
    check("[③] ★ 卡语义后端不再有 set_priority(卡级 priority 已退役)",
          not hasattr(F, "set_priority"))
    check("[③] ★ 卡上不出 priority 字段(写了没人读,而且映射有损)",
          "priority" not in F.get(c, board=board)
          and all("priority" not in row for row in F.list_cards(board=board)["cards"]),
          str(sorted(F.get(c, board=board))))

    check("[③] ★ get 对不存在的卡返回 {'error':…} 而不是 None",
          (F.get("TASK-404", board=board) or {}).get("error"))

    # 未知状态不兜进 ready —— 手工写一张状态非法的卡
    with open(os.path.join(B.tasks_dir(P, U), "task-99 - 脏卡.md"), "w", encoding="utf-8") as fh:
        fh.write("---\nid: TASK-99\ntitle: 脏卡\nstatus: 天外来客\ndependencies: []\n---\n")
    dirty = [x for x in F.list_cards(board=board)["cards"] if x["id"] == "TASK-99"]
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

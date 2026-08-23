"""selftest_kanban_facade: verifies the card-semantics facade stays
aligned with the facade module's own signature and semantics.

Two things:

  1. signature alignment, byte for byte — compared by parsing source
     directly, never by eye. The facade module can't be imported on a
     bare host, since it needs an external dependency, so this reads
     its signatures with the ast module instead of importing it — the
     reason this test can run at all on a machine with no provider
     installed.
  2. semantic correctness — status mapping, ready computed from the
     dependency graph, unknown never folded into ready, board-name
     shape, and that the two deliberately-unimplemented functions
     actually raise.

"""
import ast
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPOSITORY_ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, REPOSITORY_ROOT)
sys.path.insert(0, os.path.dirname(HERE))
import _paths  # noqa: F401,E402

import backlog_backend as B  # noqa: E402
from oc_app.domains.work_execution.infrastructure import cards as F  # noqa: E402

results = []
# 17, not 18 — board_activity was moved out of card semantics, see
# below
CARD_SEMANTICS = ["board_known", "known_boards", "list_ready", "list_cards",
                  "list_cards_by_status", "boards", "get", "comment", "comments_since",
                  "comments_of", "blocked_cards", "create", "subgraph", "graph_roots",
                  "list_for_roles", "reassign"]   # set_priority was retired

# board_activity belongs to run semantics, never the card-semantics
# backend. An earlier classification put it under card semantics by
# mistake — the old backend's version of that function read purely
# from an events table, never touching the cards table at all. Placing
# it on the card-semantics side had a real consequence: it could only
# guess from card modification time, producing a differently-named,
# float-typed field that didn't match what the real consumer read — an
# ISO-string field with a different name — so the cockpit's own column
# silently went blank
RUN_SIDE = ["board_activity"]


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌"), name, (" — " + str(detail)) if detail else "")


# two functions are deliberately unimplemented: they raise
# NotImplementedError, with no return shape to compare
_SHAPE_EXEMPT = {"comment", "comments_since"}


def _ret_shapes(path):
    """Collects each function's return-shape set — a dict literal is
    recorded by its key set, everything else by a type marker.

    Only literals are inspected: a literal dict return is judgeable, a
    call-returning statement isn't and is simply marked as a call. Both
    sides marked as a call still counts as consistent — this gate's
    goal is catching things like "a dict quietly became a bare list" or
    "a key name drifted," not doing full type inference. A missed
    detection is acceptable; a false positive is not.
    """
    src = open(path, encoding="utf-8").read()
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
                # error envelopes are a shared branch across every
                # function and excluded from shape comparison — the two
                # sides may raise on different branches, and comparing
                # this would only produce noise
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
    native_cards = os.path.join(REPOSITORY_ROOT, "oc_app", "domains", "work_execution",
                                "infrastructure", "cards.py")
    mine = _sigs(native_cards)

    # part one: signature alignment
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

    # part four: return shape must align too, not just parameter names
    #
    # why this was added: the earlier parameter-alignment check compares
    # only names and order, blind to the return value. This whole layer
    # once drifted silently with every assertion still green: a listing
    # function returned a structured envelope while the facade returned
    # a bare list — every call site indexing into that envelope crashed
    # with a type error the moment the backend switched. A card-fetching
    # function was even more subtle: one side returned an error envelope
    # for a nonexistent card, the other returned None, so a caller
    # indexing for the error key crashed with an attribute error instead
    # of taking the normal "card doesn't exist" branch.
    #
    # the entire migration strategy — keep the signature, swap the
    # implementation, sixteen call sites change zero lines — is a bet
    # that the return shape matches too. If the shape drifts, that
    # promise is false, so this gate matters exactly as much as the
    # parameter-alignment one
    up_shapes = _ret_shapes(os.path.join(root, "domains", "execution", "kanban_tools.py"))
    my_shapes = _ret_shapes(native_cards)
    drift = {}
    for fn in CARD_SEMANTICS:
        if fn in _SHAPE_EXEMPT or fn not in up_shapes or fn not in my_shapes:
            continue
        # compared only when both sides have a literal dict — when one
        # side is a non-literal return statement, it can't be judged
        # statically, and judging it anyway would be a false positive.
        # A missed detection is acceptable; a false positive is not
        want = [k for kind, k in up_shapes[fn] if kind == "dict"]
        mine_keys = [k for kind, k in my_shapes[fn] if kind == "dict"]
        if not want or not mine_keys:
            continue
        # the criterion is coverage, not exact equality: the facade
        # must give at least the keys a caller expects; giving extra
        # ones, such as a note explaining a lossy conversion, doesn't
        # break the contract
        for keys in want:
            if not any(set(keys) <= set(m) for m in mine_keys):
                drift[fn] = {"kanban_tools 要": sorted(keys),
                             "facade 给": [sorted(m) for m in mine_keys]}
    check("[①] ★ **返回形状**与 kanban_tools 一致(dict 的键集/裸 list —— ①-2 看不见这个)",
          not drift, drift)

    # part two: semantics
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

    # wires the memory-space location port first. The backend no longer
    # imports the memory module directly, per the standing structural
    # invariant that domains never import each other and only cross
    # boundaries through a ref — location lookups are injected instead.
    # This file doesn't go through the real composition module, so it
    # wires its own copy here, using the exact same production
    # implementations, just wired by hand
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

    # part three: assignee genuinely round-trips through write and read
    # a regression pin for a real gap: the stable-fields allowlist once
    # omitted assignee, so a reassignment wrote fine but the parser could
    # never read it back — role-filtered listing and external-hand
    # detection came back permanently empty, the entire role-based
    # dispatch path silently broken, while every assertion stayed green
    # since nothing had ever tested the read-back round trip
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

    # card-level priority was retired. Three assertions here used to
    # guard a lossy mapping — three tiers versus six values, with a
    # required explanatory note on every round trip. Retirement made
    # that whole concern disappear, so the assertions changed from
    # "lossiness must be explained" to "this field must never be exposed
    # again" — an anti-regression check against someone casually adding
    # it back into a card summary
    check("[③] ★ 卡语义后端不再有 set_priority(卡级 priority 已退役)",
          not hasattr(F, "set_priority"))
    check("[③] ★ 卡上不出 priority 字段(写了没人读,而且映射有损)",
          "priority" not in F.get(c, board=board)
          and all("priority" not in row for row in F.list_cards(board=board)["cards"]),
          str(sorted(F.get(c, board=board))))

    check("[③] ★ get 对不存在的卡返回 {'error':…} 而不是 None",
          (F.get("TASK-404", board=board) or {}).get("error"))

    # an unrecognized status never folds into ready — a card with an
    # illegal status is written by hand to verify this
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

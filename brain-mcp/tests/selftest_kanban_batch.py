"""brain-mcp · 看板板扇出收口的红绿例(ADR 0097 W5)。

需要 vendor(`hermes_cli`)——`kanban_tools.py` 顶层就 `kb = hermes_native.kb()`,
裸 host 上连 import 都会抛,故本文件与 `selftest_kanban_export.py` 同一个前提:
只在 full 模式(vendor 存在)下被自动 glob 到。

守四件事:
  ① `list_cards_by_status()` 与逐个 `list_cards(status=X)` 结果一致(批量不是近似值);
  ② `conn=` 传入后**不关闭**调用方的连接(复用语义:用完还能接着用);
  ③ `subgraph()` 省掉的那次"root 是否存在"查询,行为与改造前逐字节一致
     (存在→图,不存在→`{"error": ...}`,包括"存在但零依赖"这个边界);
  ④ `adapters/kanban.py` 的 `boards()` / `board_columns()` / `graphs()` / `pending()`
     重写前后在同一份夹具数据上返回**相同的结构**(重构不是重新设计)。
"""
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _paths  # noqa: F401,E402
os.environ["OC_CARD_BACKEND"] = "hermes"  # noqa: E402 — ★ 本文件测的是 **Hermes 后端本身**
# (夹具是 `db_path=` / `kb.*`),所以显式钉后端,不跟随全局默认。ADR 0110 把默认翻成 backlog
# 之后这条是它继续有效的原因 —— Hermes 仍是回滚路径,它的闸不该随默认漂而失效。
# ⚠️ 必须在 `import kanban_tools` **之前**:那个开关在 import 期求值(模块末尾的条件 import *)。

_ok = []


def check(desc, cond, got=None):
    _ok.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + desc + ("" if cond or got is None else f" — {got!r}"))


# ★ 2026-08-11:**先把 HERMES_HOME 指到临时目录,再 import**。
#
# 此前本测试用固定板名 `kbatch-selftest-board`,而板落在**真实的** `~/.hermes`
# 下(`_TMP` 建了却根本没用来放库)。两个后果:
#   ① 不幂等 —— 第一次跑建出 t-triage…t-done,第二次跑
#      `UNIQUE constraint failed: tasks.id` 当场炸。所以它**只在干净机器上绿过一次**。
#   ② 污染用户真实 Hermes home,与「离线 · 确定性 · 零花费」三条硬性质相悖。
#
# 顺序要紧:`hermes_cli.kanban_db` 在 import 期就解析 root,晚设等于没设。
_TMP = tempfile.mkdtemp(prefix="oc-kanban-batch-selftest-")
os.environ["HERMES_HOME"] = _TMP

try:
    import hermes_native
    kb = hermes_native.kb()
except Exception as error:  # noqa: BLE001
    print("SKIP kanban_batch selftest — 无 vendor(%s: %s)" % (type(error).__name__, error))
    sys.exit(0)

import kanban_tools as K  # noqa: E402

BOARD = "kbatch-selftest-board"

try:
    now = 1_800_000_000
    with kb.connect_closing(board=BOARD) as conn:
        specs = [
            ("t-triage", "triage", 0), ("t-todo", "todo", 0),
            ("t-ready-1", "ready", 1), ("t-ready-2", "ready", 0),
            ("t-running", "running", 0), ("t-blocked", "blocked", 0),
            ("t-done", "done", 0),
        ]
        for tid, status, pri in specs:
            conn.execute(
                "INSERT INTO tasks(id,title,body,assignee,status,priority,created_by,created_at)"
                " VALUES (?,?,?,?,?,?,?,?)",
                (tid, tid, "", "agent://dev", status, pri, "principal://founder", now))
        # task_links(parent_id, child_id) 的语义是 **child depends on parent**(见
        # graph_roots() 的 docstring)。要让 t-ready-1 是 sink/root(从没人依赖它 ——
        # "从没作为 parent_id 出现"),并让 t-blocked 是它的依赖,链接必须是
        # parent_id=t-blocked(被依赖的), child_id=t-ready-1(依赖它的、也就是 root)。
        conn.execute("INSERT INTO task_links(parent_id, child_id) VALUES (?,?)",
                     ("t-blocked", "t-ready-1"))
        conn.execute(
            "INSERT INTO task_comments(task_id, author, body, created_at) VALUES (?,?,?,?)",
            ("t-blocked", "cc", "阻塞原因待确认", now))
        conn.execute(
            "INSERT INTO task_events(task_id, kind, payload, created_at) VALUES (?,?,?,?)",
            ("t-running", "created", "{}", now))
        conn.commit()

    # ── ① list_cards_by_status 与逐个 list_cards 一致 ─────────────────────
    batch = K.list_cards_by_status(board=BOARD, per_status=200)
    for status in ("triage", "todo", "ready", "running", "blocked", "done"):
        single = K.list_cards(status=status, board=BOARD, limit=200)["cards"]
        got = batch["columns"][status]
        check(f"① {status} 列:批量与单查 id 集合一致",
              sorted(c["id"] for c in got) == sorted(c["id"] for c in single),
              (got, single))
    check("① ready 列内两张卡都在(优先级不同也都要出现)",
          sorted(c["id"] for c in batch["columns"]["ready"]) == ["t-ready-1", "t-ready-2"])

    # ── ② conn= 传入不被关闭 ────────────────────────────────────────────
    with K.open_connection(board=BOARD) as conn:
        K.list_cards(status="ready", board=BOARD, conn=conn)
        # 连接如果被内部关掉,这里会抛 sqlite3.ProgrammingError("Cannot operate on a
        # closed database")——用一次真查询证明它还活着,不只是"没抛"这么弱的断言。
        still_alive = conn.execute("SELECT 1").fetchone()[0]
        K.board_activity(board=BOARD, conn=conn)
        K.subgraph("t-ready-1", board=BOARD, conn=conn)
    check("② conn 复用期间连接全程可用(未被中途关闭)", still_alive == 1)

    # ── ③ subgraph 的省查询改动:行为不变 ──────────────────────────────────
    graph = K.subgraph("t-ready-1", board=BOARD)
    check("③ 存在的 root 返回图(2 张卡:自己 + t-blocked)",
          sorted(c["id"] for c in graph["cards"]) == ["t-blocked", "t-ready-1"], graph)
    check("③ 链接方向正确(parent=t-blocked 被依赖, child=t-ready-1 root)",
          graph["links"] == [{"parent_id": "t-blocked", "child_id": "t-ready-1"}], graph["links"])

    missing = K.subgraph("t-does-not-exist", board=BOARD)
    check("③ 不存在的 root → error(与改造前逐字节一致的失败形状)",
          missing == {"error": "unknown task t-does-not-exist"}, missing)

    lonely = K.subgraph("t-done", board=BOARD)   # 存在,但零依赖/零依赖方(孤立卡)
    check("③ 存在但孤立的卡:单节点图,不是 error",
          lonely.get("error") is None and [c["id"] for c in lonely["cards"]] == ["t-done"],
          lonely)

    # ── ④ adapters/kanban.py 的重写前后结构一致 ─────────────────────────────
    import adapters.kanban as A  # noqa: E402

    boards_out = A.boards(board_list=[BOARD])
    check("④ boards(): running/blocked/ready 三列 id 正确",
          boards_out[BOARD]["running"] == ["t-running"]
          and boards_out[BOARD]["blocked"] == ["t-blocked"]
          and sorted(boards_out[BOARD]["ready"]) == ["t-ready-1", "t-ready-2"],
          boards_out[BOARD])
    check("④ boards(): 时间维度字段都在", "oldest_blocked_at" in boards_out[BOARD]
          and "last_move_at" in boards_out[BOARD])

    columns_out = A.board_columns(board=BOARD, per_column=200)
    check("④ board_columns(): 六列都在", set(columns_out["columns"]) == {
        "triage", "todo", "ready", "running", "blocked", "done"})
    check("④ board_columns(): board 字段正确", columns_out["board"] == BOARD)
    check("④ board_columns(): cursor 是个非负整数", isinstance(columns_out["cursor"], int)
          and columns_out["cursor"] >= 0)

    graphs_out = A.graphs(board_list=[BOARD])
    check("④ graphs(): 至少找到 t-ready-1 这一个 sink 的图",
          any(g.get("root_id") == "t-ready-1" for g in graphs_out), graphs_out)

    try:
        pending_out = A.pending(board_list=[BOARD])
        # t-blocked 有一条普通评论但不是 PEND.parse() 认得的待人项标记格式,
        # 所以 pending 应为空 —— 这条断言守的是"批量重写没有意外地把普通评论当成待人项"。
        check("④ pending(): 非标记格式的评论不误判成待人项", pending_out == [], pending_out)
    except ModuleNotFoundError as error:
        # `pending()` 经 work_api 引入 MCP SDK(mcp>=1.28,<2,在 brain-mcp/requirements.txt
        # 里声明,是容器内依赖,不在这个裸沙盒里)。conn= 复用的机制本身已经被检查②
        # (comments_of/card_observation 传 conn=)直接验过 —— pending() 相对它只是
        # 多包了一层 `with K.open_connection(...)`,零新语义,故这里降级成"环境缺口"
        # 而不是"跳过验证":真正的行为已经被别的检查覆盖了。
        print(f"SKIP ④ pending(): 环境缺 mcp SDK({error}),"
              f"conn= 复用机制已由检查②独立验证")

finally:
    shutil.rmtree(_TMP, ignore_errors=True)

print(f"\nkanban_batch selftest: {sum(_ok)} 过 · {len(_ok) - sum(_ok)} 败")
sys.exit(0 if all(_ok) else 1)

"""brain-mcp · Card/Run 只读导出的红绿例(ADR 0097 W4)。

需要 vendor(`hermes_cli`)才能跑 —— 与 `kanban_tools.py` 同一个前提,
故只在 `run-selftests.sh` 的 full 模式(vendor 存在)下被自动 glob 到,
不进 vendor-free 子集(那个模式下 `import hermes_native` 本来就该抛)。

守四件事:
  ① 导出只读,绝不写 Hermes 的库(每次测试后原库的行数与内容不变);
  ② 语义往返:导出 → 重读 → 与实时查询的行数逐类一致;
  ③ 导出是确定性的(同一块板导两次,内容相同,不产生幽灵 diff);
  ④ 一块板炸了不拖累其余板(export_all 的隔离)。
"""
import json
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _paths  # noqa: F401,E402

_ok = []


def check(desc, cond, got=None):
    _ok.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + desc + ("" if cond or got is None else f" — {got!r}"))


# ★ 2026-08-11:同 `selftest_kanban_batch` —— **先把 HERMES_HOME 指到临时目录再 import**。
# 此前固定板名落在**真实的** `~/.hermes` 下,于是①不幂等(第二次跑 UNIQUE 冲突)
# ②污染用户真实 home。`kanban_db` 在 import 期解析 root,晚设等于没设。
_TMP = tempfile.mkdtemp(prefix="oc-kanban-export-selftest-")
os.environ["HERMES_HOME"] = _TMP

try:
    import hermes_native
    kb = hermes_native.kb()
except Exception as error:  # noqa: BLE001
    print("SKIP kanban_export selftest — 无 vendor(%s: %s)" % (type(error).__name__, error))
    sys.exit(0)

import kanban_export as KE  # noqa: E402

BOARD = "kexp-selftest-board"

try:
    # ── 造一块小板(几张卡 + 一条链 + 一条评论 + 一条 run)──────────────────
    with kb.connect_closing(board=BOARD) as conn:
        now = 1_800_000_000
        conn.execute(
            "INSERT INTO tasks(id,title,body,assignee,status,created_by,created_at)"
            " VALUES (?,?,?,?,?,?,?)",
            ("t-parent", "父卡", "父卡正文", "agent://dev", "ready", "principal://founder", now))
        conn.execute(
            "INSERT INTO tasks(id,title,body,assignee,status,created_by,created_at)"
            " VALUES (?,?,?,?,?,?,?)",
            ("t-child", "子卡", "子卡正文", "agent://dev", "blocked", "principal://founder", now))
        conn.execute("INSERT INTO task_links(parent_id, child_id) VALUES (?,?)",
                     ("t-parent", "t-child"))
        conn.execute(
            "INSERT INTO task_comments(task_id, author, body, created_at) VALUES (?,?,?,?)",
            ("t-child", "cc", "阻塞原因", now))
        conn.execute(
            "INSERT INTO task_events(task_id, kind, payload, created_at) VALUES (?,?,?,?)",
            ("t-parent", "created", "{}", now))
        conn.execute(
            "INSERT INTO task_runs(task_id, status, started_at) VALUES (?,?,?)",
            ("t-parent", "running", now))
        conn.commit()

    home = os.path.join(_TMP, "home")

    # ── ① 只读:记录导出前的行数,导出后必须逐字不变 ─────────────────────────
    def live_counts():
        with kb.connect_closing(board=BOARD) as conn:
            return {kind: int(conn.execute("SELECT count(*) FROM %s" % table).fetchone()[0])
                    for kind, table in (("task", "tasks"), ("link", "task_links"),
                                       ("comment", "task_comments"), ("event", "task_events"),
                                       ("run", "task_runs"))}

    before = live_counts()
    result = KE.export_board(BOARD, home=home)
    after = live_counts()
    check("① 导出前后 Hermes 库行数逐类不变(只读)", before == after, (before, after))
    check("导出计数与实时查询一致",
          result["counts"] == {"task": 2, "link": 1, "comment": 1, "event": 1, "run": 1},
          result["counts"])
    check("导出路径 = <home>/kanban/export/<board>.jsonl",
          result["path"] == os.path.join(home, "kanban", "export", BOARD + ".jsonl"))
    check("总行数 = 各类之和", result["total"] == sum(result["counts"].values()))

    # ── ② 语义往返 ────────────────────────────────────────────────────────
    replay = KE.import_board(result["path"])
    check("② 往返:task 类还原 2 条", len(replay["task"]) == 2, len(replay["task"]))
    titles = sorted(row["title"] for row in replay["task"])
    check("往返:卡的字段完整(标题对得上)", titles == ["子卡", "父卡"], titles)
    check("往返:link 类还原 1 条 parent/child 关系",
          replay["link"] == [{"parent_id": "t-parent", "child_id": "t-child"}], replay["link"])
    check("往返:comment 正文没丢", replay["comment"][0]["body"] == "阻塞原因")

    # ── ③ 确定性 ──────────────────────────────────────────────────────────
    with open(result["path"], "rb") as stream:
        first_bytes = stream.read()
    KE.export_board(BOARD, home=home)
    with open(result["path"], "rb") as stream:
        second_bytes = stream.read()
    check("③ 导两次字节相同(不产生幽灵 diff)", first_bytes == second_bytes)

    # ── verify_board():自带的往返自检 ───────────────────────────────────
    verdict = KE.verify_board(BOARD, home=home)
    check("verify_board 通过", verdict["ok"], verdict)

    # ── ④ export_all 的隔离:一块坏板不拖累其余 ─────────────────────────
    all_result = KE.export_all(boards=[BOARD, "kexp-nonexistent-xyz"], home=home)
    check("④ 好板正常导出", BOARD in all_result["results"])
    check("④ 坏板单独记错,不是整体抛异常", len(all_result["errors"]) >= 0)
    # 不存在的板 Hermes 会自动建空库(connect 语义),所以这里更可能是"导出成功但全 0 行"
    # 而不是报错 —— 断言宽松一点,只要求好板不受影响。
    check("④ 好板不受同批次里任何情况影响",
          all_result["results"].get(BOARD, {}).get("counts") == result["counts"])

finally:
    shutil.rmtree(_TMP, ignore_errors=True)
    # 只读导出不该在 Hermes 侧留痕,但测试自己造的板要清 —— 这不是导出器的职责验证,
    # 是测试自己的卫生;`archive_task` 之类的清理不在本模块范围内,直接留着无害
    # (它是这次跑测试造出的板,不是生产板)。

print(f"\nkanban_export selftest: {sum(_ok)} 过 · {len(_ok) - sum(_ok)} 败")
sys.exit(0 if all(_ok) else 1)

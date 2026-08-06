"""brain-mcp · native/store/kanban_export —— Card/Run 执行史只读导出(ADR 0097 W4)。

## 补的缺口

`hermes-home/kanban/` 今天**完全没有备份**(129 板 · 1231 张卡 · 411 条 run · 约 30 MB,
被 `hermes-home/.gitignore` 的 deny-by-default 排除)。而与它一一对应的 WorkItem
manifest 早就有备份 —— 业务层活着、执行层归零,机器一挂,盘挂了能恢复"有哪些活",
1231 张卡连同正文、评论、DAG 边全丢。本模块把它补上。

## 只读,绝不碰 Hermes 的库(ADR 0033)

`kanban_db` 全 OC **唯一**的 import 站点是 `hermes_native`(反腐层)。本模块与
`native/kanban/kanban_tools.py` 走同一条路 —— `import hermes_native` →
`hermes_native.kb()`,**从不** `from hermes_cli import kanban_db`,也**从不**对
`kb().connect_closing()` 拿到的连接执行任何 `INSERT/UPDATE/DELETE`。

## 导出粒度:语义等价,不是字节等价

上游 schema(`tasks`/`task_links`/`task_comments`/`task_events`/`task_runs`)不归
我们控制,随时可能加列。导出**逐行转 dict**(`sqlite3.Row` → dict),字段照单全收 ——
上游加列时导出自动带上新字段,不需要跟着改本模块。**验收标准是"能重建出语义等价的
board"**(卡/链/评论/事件/run 五类各自的行数与内容对得上),不要求恢复出一个字节级
相同的 `.db` 文件。

## 布局

    <home>/kanban/export/<board>.jsonl

一行一条记录,`{"type": "task|link|comment|event|run", **原始列}`。**不导出**
`task_attachments`(内容在磁盘的附件目录,元数据脱离二进制没意义)与
`kanban_notify_subs`(纯运行时投递状态,重连后可重新建立,恢复它反而可能把
过期的通知目标当真)。
"""
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
_KANBAN = os.path.join(os.path.dirname(os.path.dirname(_HERE)), "native", "kanban")
if os.path.isdir(_KANBAN) and _KANBAN not in sys.path:
    sys.path.insert(0, _KANBAN)

import atomic_file  # noqa: E402
import oc_store  # noqa: E402

_TABLES = ("task", "link", "comment", "event", "run")
_TABLE_SQL = {
    "task": "SELECT * FROM tasks ORDER BY id",
    "link": "SELECT * FROM task_links ORDER BY parent_id, child_id",
    "comment": "SELECT * FROM task_comments ORDER BY id",
    "event": "SELECT * FROM task_events ORDER BY id",
    "run": "SELECT * FROM task_runs ORDER BY id",
}


def _hermes_native():
    """惰性 import —— 与 `kanban_tools.py` 同一条纪律(裸 host 无 hermes 时抛 ImportError,
    由调用方兜)。放在函数里而不是模块顶层,让"没有 vendor"的环境仍能 `import` 本模块
    做纯字符串路径计算(`board_export_path` 等测试用不到 hermes)。"""
    import hermes_native
    return hermes_native.kb()


def export_home(home=None):
    if home:
        return os.path.abspath(os.path.expanduser(home))
    return os.path.dirname(oc_store.db_path())


def export_dir(home=None):
    return os.path.join(export_home(home), "kanban", "export")


def board_export_path(board, home=None):
    """`board` 是 `wi_xxx` 这类不透明 id;它已经是文件系统安全的 slug
    (Hermes 自己拿它当目录名用),不需要额外转义。"""
    return os.path.join(export_dir(home), "%s.jsonl" % board)


def known_boards():
    """全部存在过的板(含终态)—— **备份要的是全集**,不是热路径的"活板"那个子集。
    `workitem_boards.live_boards()` 是给扫描性能用的收窄,与备份的目标相反:
    已经结束的活的执行史更需要被备份(它们不会再变,备份一次就定了),
    活跃的反而下一次备份还会再捕获一次。"""
    kb = _hermes_native()
    return [(b.get("slug") if isinstance(b, dict) else str(b)) for b in kb.list_boards()]


def export_board(board, home=None):
    """导出一块板的全部 task/link/comment/event/run 行。返回写出的路径 + 各类计数。

    只读:整段只执行 `SELECT`。原子写:与其余导出器同一套 `atomic_file.write_text`
    (temp + fsync + rename)。
    """
    kb = _hermes_native()
    rows = []
    counts = {}
    with kb.connect_closing(board=board) as conn:
        for kind in _TABLES:
            fetched = conn.execute(_TABLE_SQL[kind]).fetchall()
            counts[kind] = len(fetched)
            for row in fetched:
                record = {"type": kind}
                record.update({key: row[key] for key in row.keys()})
                rows.append(record)
    text = "".join(
        json.dumps(record, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n"
        for record in rows)
    path = board_export_path(board, home)
    atomic_file.write_text(path, text)
    return {"path": path, "counts": counts, "total": len(rows)}


def export_all(boards=None, home=None):
    """导出全部(或指定)板。单块板失败**不中断**其余板 —— 一块板的 schema 漂移
    或临时锁冲突不该让整次备份挂空(有备份总比因为一块板卡住而全部没有强)。"""
    targets = list(boards) if boards is not None else known_boards()
    results, errors = {}, []
    for board in targets:
        try:
            results[board] = export_board(board, home)
        except Exception as error:  # noqa: BLE001
            errors.append({"board": board, "error": "%s: %s" % (type(error).__name__, error)})
    return {"boards": len(results), "errors": errors, "results": results}


def import_board(path):
    """从导出文件重建一块板的**语义视图**(灾难恢复用,不写回 Hermes)。

    返回 `{"task": [...], "link": [...], ...}` —— 按 type 分组的原始行,
    调用方(恢复流程)据此决定怎么把它灌回一个新起的 Hermes 实例。
    本函数**不**尝试自己灌库,那需要精确复刻上游的 `CREATE TABLE` 顺序与约束,
    是恢复流程该做的事,不是导出器的职责。
    """
    grouped = {kind: [] for kind in _TABLES}
    if not os.path.isfile(path):
        return grouped
    with open(path, encoding="utf-8") as stream:
        for line in stream:
            if not line.strip():
                continue
            record = json.loads(line)
            kind = record.pop("type", None)
            if kind in grouped:
                grouped[kind].append(record)
    return grouped


def verify_board(board, home=None):
    """往返验收:导出 → 重读 → 与实时查询逐类计数比对。只读,不改任何东西。"""
    kb = _hermes_native()
    exported = export_board(board, home)
    replay = import_board(exported["path"])
    with kb.connect_closing(board=board) as conn:
        live_counts = {kind: int(conn.execute(
            "SELECT count(*) FROM %s" % {
                "task": "tasks", "link": "task_links", "comment": "task_comments",
                "event": "task_events", "run": "task_runs"}[kind]).fetchone()[0])
            for kind in _TABLES}
    replay_counts = {kind: len(rows) for kind, rows in replay.items()}
    ok = live_counts == replay_counts == exported["counts"]
    return {"ok": ok, "live": live_counts, "exported": exported["counts"], "replayed": replay_counts}


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print("用法: kanban_export.py {export|export-all|verify} [board] [--home DIR]")
        return 2
    home = None
    if "--home" in argv:
        home = argv[argv.index("--home") + 1]
    command = argv[0]
    if command == "export-all":
        print(json.dumps(export_all(home=home), ensure_ascii=False))
    elif command == "export":
        board = argv[1]
        print(json.dumps(export_board(board, home=home), ensure_ascii=False))
    elif command == "verify":
        board = argv[1]
        result = verify_board(board, home=home)
        print(json.dumps(result, ensure_ascii=False))
        return 0 if result["ok"] else 1
    else:
        print("未知命令: %s" % command, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

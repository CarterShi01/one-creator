#!/usr/bin/env python3
"""Vendor-free selftest for the Cockpit Runs read projection."""
import contextlib
import json
import os
import sqlite3
import sys
import tempfile
import types

os.environ["OC_CARD_BACKEND"] = "hermes"  # ★ 本文件测的是 **Hermes 后端本身**(夹具是 `db_path=` /
# 假 `kb`),所以显式钉后端,不跟随全局默认。ADR 0110 把默认翻成 backlog 之后,这条是它继续有效的
# 原因 —— Hermes 仍是回滚路径,它的闸不该随默认漂而失效。
# ⚠️ 必须在 `import kanban_tools` **之前**:那个开关在 import 期求值(模块末尾的条件 `import *`)。
# 本文件的 `import _paths` 在 `main()` 里,所以钉在模块顶层而不是它后面。


class Task:
    def __init__(self, task_id, title, assignee, status, run_id=None, skills=None):
        self.id = task_id
        self.title = title
        self.assignee = assignee
        self.status = status
        self.current_run_id = run_id
        self.skills = list(skills or [])


class FakeKB:
    def __init__(self, tasks):
        self.tasks = tasks

    def list_tasks(self, _conn, status=None, limit=500):
        return [task for task in self.tasks if task.status == status][:limit]


def main():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, root)
    import _paths  # noqa: F401

    tasks = [
        Task("t_10", "外部运行", "dev", "running", 101, ["external-bridge"]),
        Task("t_11", "系统待调度", "cto", "ready"),
        Task("t_12", "等待人输入", "architect", "blocked"),
        Task("t_13", "已完成不应出现", "dev", "done"),
    ]
    fake_kb = FakeKB(tasks)
    sys.modules["hermes_native"] = types.SimpleNamespace(kb=lambda: fake_kb)
    sys.modules["team_tools"] = types.SimpleNamespace(
        role_executor=lambda role: "claude-code" if role == "dev" else None)

    import kanban_tools as K

    directory = tempfile.mkdtemp(prefix="oc-runs-")
    db = os.path.join(directory, "kanban.db")
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE tasks("
                 "id TEXT PRIMARY KEY, title TEXT, assignee TEXT, status TEXT, "
                 "current_run_id INTEGER, skills TEXT, priority INTEGER, created_at INTEGER, "
                 "created_by TEXT)")
    conn.executemany(
        "INSERT INTO tasks(id,title,assignee,status,current_run_id,skills,priority,created_at,created_by) "
        "VALUES(?,?,?,?,?,?,?,?,?)",
        [(task.id, task.title, task.assignee, task.status, task.current_run_id,
          json.dumps(task.skills) if task.skills else None, 1, idx,
          "oc-workitem:wi_10" if task.id == "t_10" else None)
         for idx, task in enumerate(tasks, 1)])
    conn.execute("CREATE TABLE task_links(parent_id TEXT, child_id TEXT)")
    conn.execute("CREATE TABLE task_events("
                 "id INTEGER PRIMARY KEY, task_id TEXT, kind TEXT, payload TEXT, created_at TEXT)")
    conn.execute("CREATE TABLE task_runs("
                 "id INTEGER PRIMARY KEY, task_id TEXT, profile TEXT, outcome TEXT, ended_at INTEGER, "
                 "summary TEXT, error TEXT)")
    conn.execute("INSERT INTO task_links(parent_id,child_id) VALUES(?,?)", ("t_7", "t_10"))
    conn.execute("INSERT INTO task_links(parent_id,child_id) VALUES(?,?)", ("t_10", "t_11"))
    conn.execute("INSERT INTO task_events(id,task_id,kind,payload,created_at) VALUES(?,?,?,?,?)",
                 (41, "t_10", "status", '{"secret":"private"}', "2026-07-28T01:00:00+08:00"))
    conn.executemany(
        "INSERT INTO task_runs(id,task_id,profile,outcome,ended_at,summary,error) VALUES(?,?,?,?,?,?,?)",
        [(1, "t_10", "dev", "completed", 100, "PRIVATE", None),
         (2, "t_11", "qa", "blocked", 200, "PRIVATE", "PRIVATE"),
         (3, "t_12", "dev", "crashed", 300, None, "PRIVATE"),
         (4, "t_12", "dev", None, None, None, None)])
    conn.commit()
    conn.close()

    @contextlib.contextmanager
    def open_db(_board=None, _db_path=None):
        opened = sqlite3.connect(db)
        opened.row_factory = sqlite3.Row
        try:
            yield opened
        finally:
            opened.close()

    K._open = open_db
    out = K.active_runs(db_path=db)["runs"]
    indexed = {item["card_id"]: item for item in out}
    closed = K.closed_runs(db_path=db, limit=2)["runs"]

    checks = [
        ("只投活跃三态", set(indexed) == {"t_10", "t_11", "t_12"}),
        ("run_id 保持整数", indexed["t_10"]["run_id"] == 101),
        ("task_links 依赖", indexed["t_10"]["depends_on"] == ["t_7"]),
        ("task_links 下游", indexed["t_10"]["unlocks"] == ["t_11"]),
        ("事件只带 metadata", indexed["t_10"]["last_event"] == {
            "id": 41, "kind": "status", "created_at": "2026-07-28T01:00:00+08:00"}),
        ("holder 结构判定", [indexed[i]["holder"] for i in ("t_10", "t_11", "t_12")]
         == ["external", "system", "human"]),
        ("closed_runs 取最新窗口并按旧到新返回", [item["run_id"] for item in closed] == [2, 3]),
        ("closed_runs 只出 metadata", set(closed[0]) == {
            "board", "run_id", "card_id", "profile", "outcome", "ended_at", "created_by"}),
    ]
    failed = [name for name, passed in checks if not passed]
    for name, passed in checks:
        print(("  ✓ " if passed else "  ✗ ") + name)
    print(f"runs projection selftest: {len(checks) - len(failed)} 过 · {len(failed)} 败")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())

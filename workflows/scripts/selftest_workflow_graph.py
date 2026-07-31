#!/usr/bin/env python3
"""Vendor-free contract double for W4 Hermes root-graph materialization."""

import contextlib
import json
import os
import pathlib
import sqlite3
import sys
import tempfile
import types


ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BRAIN = os.path.join(ROOT, "brain-mcp")
sys.path.insert(0, BRAIN)
import _paths  # noqa: F401,E402


class FakeKB:
    Path = pathlib.Path

    def __init__(self, path):
        self.path = path
        self.counter = 0
        with self.connect_closing() as conn:
            conn.executescript(
                "CREATE TABLE tasks ("
                "id TEXT PRIMARY KEY,title TEXT,body TEXT,assignee TEXT,status TEXT,"
                "priority INTEGER DEFAULT 0,max_runtime_seconds INTEGER,skills TEXT,"
                "workflow_template_id TEXT,current_step_key TEXT,created_at INTEGER,"
                "current_run_id INTEGER,created_by TEXT,result TEXT);"
                "CREATE TABLE task_links (parent_id TEXT,child_id TEXT,PRIMARY KEY(parent_id,child_id));"
                "CREATE TABLE task_events (id INTEGER PRIMARY KEY AUTOINCREMENT,task_id TEXT,"
                "kind TEXT,payload TEXT,created_at INTEGER,run_id INTEGER);"
            )

    @contextlib.contextmanager
    def connect_closing(self, path=None, board=None):
        conn = sqlite3.connect(str(path or self.path), isolation_level=None)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()

    @contextlib.contextmanager
    def write_txn(self, conn):
        conn.execute("BEGIN IMMEDIATE")
        try:
            yield conn
        except Exception:
            conn.execute("ROLLBACK")
            raise
        else:
            conn.execute("COMMIT")

    def get_task(self, conn, task_id):
        row = conn.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
        return types.SimpleNamespace(**dict(row)) if row else None

    def _append_event(self, conn, task_id, kind, payload=None, run_id=None):
        conn.execute(
            "INSERT INTO task_events(task_id,kind,payload,created_at,run_id) VALUES(?,?,?,?,?)",
            (task_id, kind, json.dumps(payload) if payload else None, 1, run_id),
        )

    def decompose_triage_task(self, conn, task_id, *, root_assignee, children,
                              author=None, auto_promote=True):
        root = self.get_task(conn, task_id)
        if root is None or root.status != "triage":
            return None
        child_ids = []
        with self.write_txn(conn):
            for child in children:
                self.counter += 1
                child_id = "t_child_%d" % self.counter
                conn.execute(
                    "INSERT INTO tasks(id,title,body,assignee,status,created_at,created_by) "
                    "VALUES(?,?,?,?,?,?,?)",
                    (child_id, child["title"], child.get("body"), child.get("assignee"),
                     "todo", 1, author),
                )
                child_ids.append(child_id)
            for index, child in enumerate(children):
                for parent_index in child.get("parents") or []:
                    conn.execute(
                        "INSERT INTO task_links(parent_id,child_id) VALUES(?,?)",
                        (child_ids[parent_index], child_ids[index]),
                    )
            for child_id in child_ids:
                conn.execute(
                    "INSERT INTO task_links(parent_id,child_id) VALUES(?,?)",
                    (child_id, task_id),
                )
            conn.execute(
                "UPDATE tasks SET status='todo',assignee=? WHERE id=?",
                (root_assignee, task_id),
            )
            self._append_event(conn, task_id, "decomposed", {"child_ids": child_ids})
        if auto_promote:
            self.recompute_ready(conn)
        return child_ids

    def recompute_ready(self, conn, failure_limit=None):
        with self.write_txn(conn):
            rows = conn.execute("SELECT id FROM tasks WHERE status='todo'").fetchall()
            for row in rows:
                parents = conn.execute(
                    "SELECT t.status FROM task_links l JOIN tasks t ON t.id=l.parent_id "
                    "WHERE l.child_id=?", (row["id"],)
                ).fetchall()
                if all(parent["status"] in ("done", "archived") for parent in parents):
                    conn.execute("UPDATE tasks SET status='ready' WHERE id=?", (row["id"],))

    def archive_task(self, conn, task_id):
        conn.execute("UPDATE tasks SET status='archived' WHERE id=?", (task_id,))
        return True


DB = os.path.join(tempfile.mkdtemp(prefix="oc-workflow-graph-"), "kanban.db")
FAKE = FakeKB(DB)
sys.modules["hermes_native"] = types.SimpleNamespace(kb=lambda: FAKE)
import kanban_tools as K  # noqa: E402


def add_root(task_id):
    with FAKE.connect_closing() as conn:
        conn.execute(
            "INSERT INTO tasks(id,title,status,created_at,created_by) VALUES(?,?,?,?,?)",
            (task_id, "root", "triage", 1, "oc-workitem"),
        )


def children():
    return [
        {"step_key": "build", "title": "Build", "body": "brief", "assignee": "dev",
         "parents": [], "skills": ["software-development"], "workspace_kind": "scratch"},
        {"step_key": "verify", "title": "Verify", "body": "brief", "assignee": "qa",
         "parents": [0], "gate": "human", "workspace_kind": "scratch"},
    ]


def main():
    checks = []

    def check(name, condition):
        checks.append(bool(condition))
        print(("PASS " if condition else "FAIL ") + name)

    add_root("t_root")
    first = K.instantiate_template_graph(
        "t_root", children(), "contract-flow", "cto", db_path=DB)
    check("native decomposition creates step map", first.get("ok") and set(first["tasks"]) == {"build", "verify"})
    with FAKE.connect_closing() as conn:
        build = conn.execute("SELECT * FROM tasks WHERE id=?", (first["tasks"]["build"],)).fetchone()
        verify = conn.execute("SELECT * FROM tasks WHERE id=?", (first["tasks"]["verify"],)).fetchone()
        root = conn.execute("SELECT * FROM tasks WHERE id='t_root'").fetchone()
        edge = conn.execute(
            "SELECT 1 FROM task_links WHERE parent_id=? AND child_id=?",
            (build["id"], verify["id"]),
        ).fetchone()
    check("template metadata and skills survive native decomposition",
          build["workflow_template_id"] == "contract-flow"
          and build["current_step_key"] == "build"
          and json.loads(build["skills"]) == ["software-development"])
    check("parents and sticky human state survive", edge is not None and verify["status"] == "blocked")
    check("root remains the coordinator completion sink",
          root["status"] == "todo" and root["assignee"] == "cto"
          and root["current_step_key"] == "__root__")

    second = K.instantiate_template_graph(
        "t_root", children(), "contract-flow", "cto", db_path=DB)
    check("retry dedupes the native graph", second.get("deduped") and second["tasks"] == first["tasks"])
    graph = K.subgraph("t_root", db_path=DB)
    check("root dependency closure contains every Card", len(graph.get("cards") or []) == 3)

    add_root("t_recover")
    with FAKE.connect_closing() as conn:
        native = [{"title": item["title"], "body": item["body"],
                   "assignee": item["assignee"], "parents": item["parents"]}
                  for item in children()]
        FAKE.decompose_triage_task(
            conn, "t_recover", root_assignee="cto", children=native,
            author="workflow-instantiate", auto_promote=False)
    recovered = K.instantiate_template_graph(
        "t_recover", children(), "contract-flow", "cto", db_path=DB)
    check("post-decompose crash recovers child ids from root event",
          recovered.get("ok") and set(recovered["tasks"]) == {"build", "verify"})

    add_root("t_foreign")
    with FAKE.connect_closing() as conn:
        FAKE.decompose_triage_task(
            conn, "t_foreign", root_assignee="cto",
            children=[{"title": "Other", "assignee": "dev", "parents": []}],
            author="auto-decomposer", auto_promote=False)
    foreign = K.instantiate_template_graph(
        "t_foreign", [{"step_key": "build", "title": "Build", "assignee": "dev",
                       "parents": []}], "contract-flow", "cto", db_path=DB)
    check("unrelated auto-decomposition is never adopted", "error" in foreign)

    canceled = K.cancel_subgraph("t_root", db_path=DB)
    check("cancel archives the complete dependency closure",
          canceled.get("ok") and set(canceled["archived"]) == {"t_root", *first["tasks"].values()})

    passed = sum(checks)
    print("workflow graph selftest: %d passed, %d failed" % (passed, len(checks) - passed))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())

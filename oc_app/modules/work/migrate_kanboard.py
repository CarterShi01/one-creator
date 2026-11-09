"""One-time import of Kanboard Work into the Object DB Work authority.

    python -m oc_app.modules.work.migrate_kanboard --url http://kanboard/jsonrpc.php \\
        --token-env KANBOARD_API_TOKEN [--apply]

Every OC board (``<project>/_work``) is copied with its original Task ids,
column status, archive state, OC metadata, "is blocked by" links and
comments; ``date_modification`` becomes the revision so recency order and
existing ``kanban://`` references stay valid.  Without ``--apply`` the command
only reports what it would import.  Re-running is safe: Tasks already present
are skipped.  Kanboard itself is never modified.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any

from .adapters.kanboard import _STATUS_BY_COLUMN, _comment
from .adapters.projection import META_KEYS

_SUFFIX = "/_work"


def _read_board(kb, project_row: dict) -> list[dict[str, Any]]:
    project = str(project_row["name"])[: -len(_SUFFIX)]
    project_id = int(project_row["id"])
    columns = {int(row["id"]): str(row["title"]).lower()
               for row in kb.get_columns(project_id=project_id) or []}
    tasks = []
    for status_id in (1, 0):
        for row in kb.get_all_tasks(project_id=project_id, status_id=status_id) or []:
            task_id = int(row["id"])
            metadata = {key: str(value) for key, value in
                        dict(kb.get_task_metadata(task_id=task_id) or {}).items()
                        if key in META_KEYS}
            dependencies = [
                int(link["task_id"]) for link in kb.get_all_task_links(task_id=task_id) or []
                if link.get("label") == "is blocked by"
            ]
            comments = [_comment(comment) for comment in sorted(
                kb.get_all_comments(task_id=task_id) or [],
                key=lambda value: int(value.get("id") or 0))]
            status = _STATUS_BY_COLUMN.get(columns.get(int(row.get("column_id") or 0), ""), "todo")
            tasks.append({
                "project": project,
                "task_id": task_id,
                "title": str(row.get("title") or ""),
                "description": str(row.get("description") or ""),
                "status": status,
                "active": status_id == 1,
                "revision": int(row.get("date_modification") or 0),
                "metadata": metadata,
                "dependencies": dependencies,
                "comments": comments,
            })
    return tasks


def read_kanboard(client) -> list[dict[str, Any]]:
    with client as kb:
        boards = [row for row in kb.get_all_projects() or []
                  if str(row.get("name") or "").endswith(_SUFFIX)]
        return [task for board in boards for task in _read_board(kb, board)]


def import_tasks(store, tasks: list[dict[str, Any]]) -> dict[str, int]:
    imported = skipped = 0
    for task in tasks:
        created = store.import_task(**{key: task[key] for key in (
            "project", "task_id", "title", "description", "status", "active", "revision",
            "metadata", "dependencies", "comments")})
        imported += int(created)
        skipped += int(not created)
    for task in tasks:
        store.import_dependencies(task["task_id"], task["dependencies"])
    return {"imported": imported, "skipped": skipped}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", required=True, help="Kanboard JSON-RPC URL")
    parser.add_argument("--token-env", default="KANBOARD_API_TOKEN",
                        help="environment variable holding the Kanboard API token")
    parser.add_argument("--apply", action="store_true", help="write into the Object DB")
    args = parser.parse_args(argv)
    token = os.environ.get(args.token_env, "")
    if not token:
        print(json.dumps({"ok": False, "error": f"{args.token_env} is empty"}))
        return 2
    from kanboard import Client

    tasks = read_kanboard(Client(args.url, "jsonrpc", token, timeout=30))
    summary: dict[str, Any] = {
        "ok": True, "apply": bool(args.apply), "boards": len({task["project"] for task in tasks}),
        "tasks": len(tasks), "comments": sum(len(task["comments"]) for task in tasks),
    }
    if args.apply:
        from oc_app.bootstrap.storage import configure_storage
        from .adapters.objectdb_store import ObjectDbWorkStore

        _, runtime = configure_storage()
        runtime.check()
        summary.update(import_tasks(ObjectDbWorkStore(factory=runtime.relational), tasks))
    print(json.dumps(summary, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())

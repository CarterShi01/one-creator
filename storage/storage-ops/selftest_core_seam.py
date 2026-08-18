#!/usr/bin/env python3
"""Exercise the non-Memory OC core against one activated Storage root."""

from __future__ import annotations

import os
import sys
import tempfile
import importlib.util
from pathlib import Path


REPO = Path(__file__).resolve().parents[2]
BRAIN = REPO / "brain-mcp"
TEAM = REPO / "team"
for item in (REPO, BRAIN, TEAM):
    if str(item) not in sys.path:
        sys.path.insert(0, str(item))

import _paths  # noqa: F401,E402
import audit  # noqa: E402
import memory_space  # noqa: E402
import mutation_contract  # noqa: E402
import object_store  # noqa: E402
import oc_export  # noqa: E402
import oc_store  # noqa: E402
import ownership  # noqa: E402
import projects_registry  # noqa: E402
import reflux  # noqa: E402
import resource_tools  # noqa: E402
import storage  # noqa: E402
import storage_port  # noqa: E402
import tool_audit  # noqa: E402
import users_store  # noqa: E402
import wiring  # noqa: E402
from storage import paths as oc_paths  # noqa: E402


def main():
    checks = []

    def check(name, condition, got=None):
        ok = bool(condition)
        checks.append(ok)
        print(("PASS " if ok else "FAIL ") + name)
        if not ok and got is not None:
            print("  got: %r" % (got,))

    saved = {name: os.environ.get(name) for name in (
        "OC_STORAGE_ROOT", "HERMES_HOME", "OC_MCP_PRINCIPAL")}
    try:
        with tempfile.TemporaryDirectory(prefix="oc-storage-core-seam-") as temporary:
            root = Path(temporary).resolve()
            os.environ["OC_STORAGE_ROOT"] = str(root)
            os.environ["HERMES_HOME"] = "/trap/provider-home"
            os.environ["OC_MCP_PRINCIPAL"] = "carter"
            storage.activate_scope(storage.MEMORY_WORK_SCOPE, mode="fresh",
                                   source_digest="sha256:core-seam")
            storage.activate_scope(storage.OC_CORE_SCOPE, mode="fresh",
                                   source_digest="sha256:core-seam")
            storage.activate_scope(storage.OBJECT_DB_SCOPE, mode="fresh",
                                   source_digest="sha256:core-seam")
            wiring.wire_storage_custody(memory_space)

            expected = {
                # P13 fresh cut:the central Object DB is one writer-owned store;
                # principal isolation is rows/scope, not per-user SQLite files.
                "db": root / "state/oc.db",
                "project": root / "durable/git/projects/storage-seam/project.yaml",
                "squad": root / "durable/git/projects/storage-seam/squad.yaml",
                "users": root / "durable/git/platform/users.json",
                "ownership": root / "durable/git/platform/ownership.json",
                "reflux": root / "durable/git/ledgers/reflux",
                "common_resource": root / "durable/git/global/resources",
                "project_docs": root / "durable/git/projects/storage-seam/docs",
                "usage": root / "durable/git/ledgers/usage/resource-usage.jsonl",
            }
            actual = {
                "db": Path(oc_store.db_path()),
                "project": Path(projects_registry.yaml_path("storage-seam")),
                "squad": Path(projects_registry.squad_path("storage-seam")),
                "users": Path(users_store.path()),
                "ownership": Path(ownership.path()),
                "reflux": Path(reflux._reflux_dir()),
                "common_resource": Path(resource_tools.common_root()),
                "project_docs": Path(resource_tools.project_resource_root(
                    "storage-seam", "docs")),
                "usage": Path(oc_paths.oc_ledger("resource-usage.jsonl")),
            }
            check("核心地址全部来自同一个 Storage root", actual == expected, actual)
            check("诱饵 HERMES_HOME 未泄漏进核心地址",
                  all("/trap/" not in str(path) for path in actual.values()), actual)

            audit_root = root / "durable/git/ledgers/audit"
            check("三类审计共用 Catalog audit ledger",
                  Path(audit.log_path()) == audit_root / "cross-domain.jsonl"
                  and Path(tool_audit.log_path()) == audit_root / "tool-calls.jsonl"
                  and Path(mutation_contract.log_path()) == audit_root / "mutations.jsonl")
            desk_events = []
            desk = storage_port.desk("carter", audit=desk_events.append)
            desk_file = desk.write("seam.txt", b"desk-seam")
            check("Desk port 按 principal 注入最终 Storage 根",
                  desk.root == root / "durable/desks/carter"
                  and (desk.root / "seam.txt").read_bytes() == b"desk-seam"
                  and desk_file["ref"] == "desk://carter/seam.txt"
                  and desk_events[0]["principal"] == "carter")
            check("Recovery export 只解析到 recovery store",
                  Path(oc_export.workitem_path("storage-seam", "wi_123-demo")) ==
                  root / "durable/git/exports/tenants/carter/workitems/"
                  "storage-seam/wi_123-demo.yaml"
                  and Path(oc_export.records_path()) ==
                  root / "durable/git/exports/tenants/carter/records/index.jsonl")
            context_path = REPO / "project/workitem/workitem-ops/create_context.py"
            context_spec = importlib.util.spec_from_file_location("oc_context_scaffolder", context_path)
            context_module = importlib.util.module_from_spec(context_spec)
            context_spec.loader.exec_module(context_module)
            context_root = root / "durable/git/projects"
            check("仓外 Context scaffolder 也只经 Storage work.unit 寻址",
                  Path(context_module.work_root()) == context_root
                  and Path(context_module.unit_path(
                      os.fspath(context_root), "storage-seam", "wi_123-demo")) ==
                  root / "durable/git/projects/storage-seam/work/wi_123-demo")

            projects_registry.write("storage-seam", {"slug": "storage-seam"})
            users_store.ensure_owner("carter", plain="storage-seam-password")
            ownership.claim("cron", "storage-seam-job", "carter")
            with oc_store.connect_closing() as connection:
                db_version = connection.execute("PRAGMA user_version").fetchone()[0]
                db_ok = db_version == object_store.SCHEMA_VERSION
            check("Project/platform/SQLite 实写只发生在最终地址",
                  expected["project"].is_file() and expected["users"].is_file()
                  and expected["ownership"].is_file() and expected["db"].is_file()
                  and db_ok,
                  {name: path.is_file() for name, path in expected.items()
                   if name in {"project", "users", "ownership", "db"}}
                  | {"db_schema": db_ok, "db_version": db_version,
                     "object_schema": object_store.SCHEMA_VERSION})
    finally:
        for name, value in saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value

    print("\ncore Storage seam selftest: %d 过 · %d 败" % (
        sum(checks), len(checks) - sum(checks)))
    return 0 if all(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())

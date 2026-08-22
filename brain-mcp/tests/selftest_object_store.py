#!/usr/bin/env python3
"""Exercise the central Object DB schema, repositories, CAS, and data scope."""

import os
import sys
import tempfile

BRAIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(BRAIN)
for path in (os.path.join(BRAIN, "kernel"), REPO):
    if path not in sys.path:
        sys.path.insert(0, path)

import object_scope  # noqa: E402
import object_store  # noqa: E402
from domain import ConflictError, default_context_config  # noqa: E402
from object_repository import ObjectRows  # noqa: E402
from oc_app.domains.workitem.models import default_workitem_context  # noqa: E402


CHECKS = []


def check(label, condition, got=None):
    print(("  ✓ " if condition else "  ✗ ") + label +
          ("" if condition else "  | got: %r" % (got,)))
    CHECKS.append(bool(condition))


def main():
    with tempfile.TemporaryDirectory() as temporary:
        path = os.path.join(temporary, "oc.db")
        object_store.reset_init_cache()
        with object_store.connect_closing(path) as connection:
            check("Center schema initializes", object_store.table_counts(connection)["project"] == 0)
            check("Center schema has one version",
                  connection.execute("PRAGMA user_version").fetchone()[0] ==
                  object_store.SCHEMA_VERSION)

        areas = ObjectRows("area", path=path)
        areas.put_row("work", {"owner_ref": "principal://founder", "status": "active",
                               "revision": 1, "created_at": "t0", "updated_at": "t0",
                               "title": "Work"})
        goals = ObjectRows("goal", path=path)
        goals.put_row("ship", {"owner_ref": "principal://founder", "area": "work",
                               "status": "active", "revision": 1,
                               "created_at": "t0", "updated_at": "t0",
                               "title": "Ship", "context": default_context_config(
                                   memory_scopes=("project",), inheritance=("project",))})
        projects = ObjectRows("project", path=path)
        projects.put_row("public", {"owner_ref": "principal://founder",
                                    "status": "active", "exposure": "public", "revision": 1,
                                    "created_at": "t0", "updated_at": "t0",
                                    "title": "Public", "members": [],
                                    "context": default_context_config(inheritance=("goals",))})
        projects.put_row("private", {"owner_ref": "principal://founder",
                                     "status": "active", "exposure": "private", "revision": 1,
                                     "created_at": "t0", "updated_at": "t0",
                                     "title": "Private", "members": ["partner"],
                                     "context": default_context_config(inheritance=("goals",))})
        workitems = ObjectRows("workitem", path=path)
        workitem_ref = "workitem://public/wi_object_store"
        unit_ref = "work://public/wi_object_store-test"
        workitems.put_row(workitem_ref, {
            "id": "wi_object_store", "project_ref": "project://public",
            "created_by_ref": "principal://founder", "status": "active",
            "runtime": {"board_ref": "kanban://public/wi_object_store-test",
                        "root_card_ref": None, "binding_state": "pending",
                        "last_error": None},
            "context": default_workitem_context(unit_ref),
            "revision": 1, "created_at": "t0", "updated_at": "t0",
            "title": "Object-backed WorkItem"})

        check("Goal context round-trips",
              goals.get_row("ship")["context"]["version"] == 1)
        check("Project members round-trip", projects.get_row("private")["members"] == ["partner"])
        check("Public and member projects are visible",
              object_scope.visible_projects("partner", path=path) == ["private", "public"],
              object_scope.visible_projects("partner", path=path))
        try:
            object_scope.require_project("other", "private", path=path)
        except KeyError:
            check("Private project denial matches absence", True)
        else:
            check("Private project denial matches absence", False)

        changed = projects.get_row("public")
        changed["revision"] = 2
        changed["title"] = "Changed"
        projects.put_row("public", changed, expected=1)
        check("CAS update advances the row", projects.get_row("public")["revision"] == 2)
        try:
            projects.put_row("public", changed, expected=1)
        except ConflictError:
            check("Stale CAS is rejected", True)
        else:
            check("Stale CAS is rejected", False)

    print("\nobject store selftest: %d passed · %d failed" %
          (sum(CHECKS), len(CHECKS) - sum(CHECKS)))
    return all(CHECKS)


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)

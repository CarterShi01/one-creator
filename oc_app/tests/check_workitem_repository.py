"""WorkItem Object DB mapping, diagnostics, and CAS contract."""

from __future__ import annotations

import tempfile
from pathlib import Path

from oc_app.modules.project.adapters import ObjectDbProjectRepository
from oc_app.modules.project.domain import Project
from oc_app.modules.workitem.adapters import ObjectDbWorkItemRepository
from oc_app.modules.workitem.adapters.objectdb_repository import WorkItemConflictError
from oc_app.tests.check_workitem_model import payload
from oc_app.modules.workitem.domain import WorkItem


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="oc-app-workitem-repo-") as directory:
        path = Path(directory) / "oc.db"
        ObjectDbProjectRepository(path).put(Project.model_validate({"slug": "one-creator", "title": "One Creator", "category": "product", "area": "product",
            "description": "A product for creating and operating projects.", "owner_ref": "principal://founder", "revision": 1, "created_at": "t", "updated_at": "t"}), expected_revision=None)
        repo = ObjectDbWorkItemRepository(path)
        item = WorkItem.model_validate(payload())
        assert repo.put(item, expected_revision=None)
        assert repo.item(item.ref).runtime.last_error is None
        values = item.model_dump(mode="json")
        values["revision"], values["updated_at"] = 2, "u"
        values["runtime"]["last_error"] = "runner refused the binding"
        assert not repo.put(WorkItem.model_validate(values), expected_revision=1)
        assert repo.item(item.ref).runtime.last_error == "runner refused the binding"
        values["revision"], values["updated_at"] = 3, "batch"
        update = WorkItem.model_validate(values)
        try:
            # The second CAS sees the first update inside the transaction and
            # conflicts; the first update must be rolled back with it.
            repo.put_many([(update, 2), (update, 2)])
        except WorkItemConflictError:
            pass
        else:
            raise AssertionError("put_many must reject a conflicting batch")
        assert repo.item(item.ref).revision == 2
    print("oc_app WorkItem repository: row mapping, runtime diagnostic, and CAS pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

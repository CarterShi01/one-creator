"""Isolated receipt for the staged WorkItem view bridge."""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "brain-mcp") not in sys.path:
    sys.path.insert(0, str(ROOT / "brain-mcp"))
if str(ROOT / "brain-mcp" / "kernel") not in sys.path:
    sys.path.insert(0, str(ROOT / "brain-mcp" / "kernel"))

import _paths  # noqa: E402,F401
import oc_app_bridge  # noqa: E402
from oc_app.domains.project.infrastructure import ObjectDbProjectRepository  # noqa: E402
from oc_app.domains.project.models import Project  # noqa: E402
from oc_app.domains.workitem.infrastructure import ObjectDbWorkItemRepository  # noqa: E402
from oc_app.domains.workitem.use_cases import create_workitem  # noqa: E402


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="oc-app-workitem-bridge-") as directory:
        path = Path(directory) / "oc.db"
        ObjectDbProjectRepository(path).put(Project.model_validate({
            "slug": "demo", "title": "Demo", "category": "product", "area": "product",
            "description": "Demo.", "owner_ref": "principal://founder", "revision": 1,
            "created_at": "t", "updated_at": "t"}), expected_revision=None)
        repository = ObjectDbWorkItemRepository(path)
        created = create_workitem(
            repository, project_ref="project://demo", title="Bridge view", objective="Verify host ports.",
            labels={"kind": "feature", "intent": "build", "source": "founder", "impact": "low",
                    "urgency": "normal", "risk": "low", "horizon": "this-cycle", "tags": []},
            created_by_ref="principal://founder", request_id="bridge", now=lambda: "t",
            project_exists=lambda ref: ref == "project://demo", goal_exists=lambda _ref: False,
            success_criteria=["Bridge view keeps runtime facts outside the domain."])
        calls = []
        execution = {"known": False, "reason": "pending"}
        context = {"materialized": False}
        view = oc_app_bridge.workitem_view(
            created["ref"], repository=repository,
            execution=lambda item: calls.append(("execution", item.ref)) or execution,
            context_state=lambda item: calls.append(("context", item.ref)) or context)
        assert view["workitem"]["ref"] == created["ref"]
        assert view["execution"] == execution
        assert view["context"] == context
        assert calls == [("execution", created["ref"]), ("context", created["ref"])]
        assert (view["concerns"]["unanswered"] == ["success:0"]
                and view["concerns"]["concerns"][0]["ref"] == "success:0"), view["concerns"]
        actual_list = oc_app_bridge.workitem_list("project://demo", repository=repository)
        assert (actual_list["errors"] == [] and len(actual_list["items"]) == 1
                and actual_list["items"][0]["id"] == created["ref"].rsplit("/", 1)[1]), actual_list
    print("oc_app Brain WorkItem bridge: view carries domain concerns and host runtime facts through ports")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

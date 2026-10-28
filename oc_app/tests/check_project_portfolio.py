"""Project portfolio summary stays factual and uses the unified Project model."""

from __future__ import annotations

from oc_app.modules.project.application import ProjectPortfolioApplication


class Projects:
    def list_projects(self) -> dict:
        return {"projects": [
            {"slug": "venture", "title": "Venture", "parent": None,
             "types": ["area"], "tags": [], "status": "active"},
            {"slug": "ship", "title": "Ship", "parent": "venture",
             "types": ["goal"], "tags": ["goal:first-users"], "status": "active"},
        ]}


class Work:
    def list_tasks(self, project: str, *, include_archived: bool = False,
                   limit: int = 500) -> dict:
        assert not include_archived and limit == 500
        if project == "ship":
            return {"tasks": [
                {"id": "1", "status": "running"},
                {"id": "2", "status": "blocked"},
                {"id": "3", "status": "running"},
            ], "truncated": False}
        return {"tasks": [], "truncated": False}


def main() -> int:
    application = ProjectPortfolioApplication(Projects(), Work())
    all_projects = application.snapshot()
    assert all_projects["schema_version"] == 2
    assert all_projects["summary"] == {
        "projects": 2, "work": {"blocked": 1, "running": 2},
    }
    goals = application.snapshot(tag="goal:first-users")
    assert [row["slug"] for row in goals["projects"]] == ["ship"]
    assert goals["projects"][0]["work"] == {"blocked": 1, "running": 2}
    typed_goals = application.snapshot(project_type="goal")
    assert [row["slug"] for row in typed_goals["projects"]] == ["ship"]
    assert typed_goals["filters"] == {
        "project": None, "type": "goal", "tag": None,
    }
    assert application.snapshot(project="venture")["summary"]["projects"] == 1
    try:
        application.snapshot(project="missing")
    except ValueError as error:
        assert str(error) == "unknown project: missing"
    else:
        raise AssertionError("unknown Project filter was accepted")
    print("Project portfolio: unified Project/Work factual snapshot pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

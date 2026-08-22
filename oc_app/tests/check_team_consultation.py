"""Characterize Team's project roster, routing and resource-candidate projections."""

import sys
from pathlib import Path

from oc_app.domains.team.infrastructure import TeamYamlRepository
from oc_app.domains.team.use_cases import consult, manifest, project_roster, project_scope_roster, resource_candidates, roster_query, routing_surface


def main() -> int:
    brain = Path(__file__).resolve().parents[2] / "brain-mcp"
    sys.path.insert(0, str(brain))
    import _paths  # noqa: F401
    import routing
    import team_tools as legacy

    repository = TeamYamlRepository()
    for project in (None, "one-creator"):
        new = project_roster(repository, project)
        old = legacy.project_roster(project)
        assert _routing_rows(new) == _routing_rows(old)
        assert routing_surface(repository, project) == routing.routing_surface(old)
    scope = "division ~ engineering"
    assert _routing_rows(project_scope_roster(repository, "one-creator", scope)) == _routing_rows(legacy.scoped_roster("one-creator", scope))
    assert resource_candidates(repository, "one-creator", "claude-code") == legacy.project_resource_candidates("one-creator", "claude-code")
    for arguments in ({}, {"role": "dev"}, {"division": "engineering"}, {"capability": "GitHub"}, {"role": "missing"}):
        assert roster_query(repository, **arguments) == legacy.roster_query(**arguments)
    assert manifest(repository) == legacy.team_manifest()
    for question in ("调研竞争对手", "这个任务该派给谁:修复 API bug", "zzzz"):
        assert consult(repository, question) == legacy.consult(question)
    assert consult(repository, "") == legacy.consult("")
    print("oc_app Team: project roster, routing contract, scoped selector and candidates match legacy")
    return 0


def _routing_rows(rows):
    return [{"name": row.get("name"), "description": row.get("description"), "hand": row.get("hand"), "project": row.get("project"), "division": row.get("division")} for row in rows]


if __name__ == "__main__":
    raise SystemExit(main())

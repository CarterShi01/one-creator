"""Characterize Team's project roster, routing and resource-candidate projections."""

from oc_app.domains.team.infrastructure import TeamYamlRepository
from oc_app.domains.team.use_cases import consult, manifest, project_roster, project_scope_roster, resource_candidates, roster_query, routing_surface


def main() -> int:
    repository = TeamYamlRepository()
    all_roles = project_roster(repository)
    project_roles = project_roster(repository, "one-creator")
    assert all_roles and project_roles
    assert {row["name"] for row in project_roles} <= {row["name"] for row in all_roles}
    surface = routing_surface(repository, "one-creator")
    assert surface["available"] and surface["plan_contract"]["hard"]
    scope = "division ~ engineering"
    scoped = project_scope_roster(repository, "one-creator", scope)
    assert scoped and all(row.get("division") == "engineering" for row in scoped)
    candidates = resource_candidates(repository, "one-creator", "claude-code")
    assert set(candidates["candidates"]) == {"skill", "mcp", "cc-plugin"}
    assert roster_query(repository)["count"] == len(all_roles)
    assert roster_query(repository, role="missing")["error"] == "unknown role missing"
    document = manifest(repository)
    assert document["roles"] and document["super_team"]["roles"] == len(all_roles)
    assert consult(repository, "这个任务该派给谁:修复 API bug")["question"]
    assert consult(repository, "")["error"] == "empty question"
    print("oc_app Team: project roster, routing contract, scoped selector and candidates pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

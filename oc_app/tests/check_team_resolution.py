"""Differential read characterization for Team resolver semantics."""

from team import api as legacy

from oc_app.domains.team.infrastructure import TeamYamlRepository
from oc_app.domains.team.use_cases import role_view


def main() -> int:
    repository = TeamYamlRepository(); roster, catalog = repository.roster(), repository.catalog()
    for role in roster["roles"]:
        new, old = role_view(role, roster, catalog), legacy.role_view(role["name"])
        for field in ("name", "hand", "project", "division", "model", "description", "skills", "mcp", "mcp_grants", "plugins", "toolsets", "is_orchestrator", "execution"):
            assert new[field] == old[field], (role["name"], field, new[field], old[field])
    print("oc_app Team: Role/Resource resolver differential for every declared role passes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

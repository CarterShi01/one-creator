"""Invariant checks for Team's native declaration resolver."""

from oc_app.domains.team.infrastructure import TeamYamlRepository
from oc_app.domains.team.use_cases import role_view


def main() -> int:
    repository = TeamYamlRepository(); roster, catalog = repository.roster(), repository.catalog()
    for role in roster["roles"]:
        resolved = role_view(role, roster, catalog)
        assert resolved["name"] == role["name"]
        assert resolved["hand"] and resolved["project"]
        assert set(resolved["mcp_grants"]).issubset(set(resolved["mcp"]))
        assert all("/" in ref for ref in resolved["oc_app_grants"])
    cockpit = role_view(next(role for role in roster["roles"] if role["name"] == "oc-cockpit"), roster, catalog)
    assert not cockpit["mcp"] and cockpit["oc_app_grants"]
    print("oc_app Team: native Role/Resource resolver invariants pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

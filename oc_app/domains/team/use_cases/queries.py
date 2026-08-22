from ..models import TeamRepository, matches, parse_selector
from .resolution import normalize_resources, role_view


def roster_views(repository: TeamRepository) -> list[dict]:
    roster, catalog = repository.roster(), repository.catalog()
    return [role_view(row, roster, catalog) for row in roster.get("roles") or [] if isinstance(row, dict) and row.get("name")]


def role(repository: TeamRepository, name: str) -> dict:
    for row in roster_views(repository):
        if row["name"] == name: return row
    raise KeyError(name)


def resources(repository: TeamRepository, project: str | None = None, hand: str | None = None) -> list[dict]:
    return [row for row in normalize_resources(repository.catalog()) if (project is None or (row.get("labels") or {}).get("project", "*") in {"*", project}) and (hand is None or (row.get("labels") or {}).get("hand", "*") in {"*", hand})]


def scoped_roster(repository: TeamRepository, selector: str) -> list[dict]:
    roster, catalog, selector_ast = repository.roster(), repository.catalog(), parse_selector(selector)
    defaults = roster.get("defaults") or {}; result = []
    for row in roster.get("roles") or []:
        labels = dict(defaults.get("labels") or {}) | dict(row.get("labels") or {}); labels.setdefault("project", "*"); labels["name"] = row.get("name")
        if matches(selector_ast, labels): result.append(role_view(row, roster, catalog))
    return result

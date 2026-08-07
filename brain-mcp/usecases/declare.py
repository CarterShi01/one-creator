"""Use cases for declaration writes."""


def _appliers():
    """惰性接 applier 与入境校验。返回 (appliers 模块, ingress 模块)。"""
    import appliers as A
    import ingress as I
    return A, I


def project_upsert(slug, description, title=None, category=None, division=None,
                   area=None, goals=None, members=None, intent_id=None):
    A, I = _appliers()
    it = I.validate({
        "id": intent_id or "mcp-project", "target": "project", "op": "upsert",
        "slug": slug, "title": title, "category": category, "division": division,
        "area": area, "goals": goals, "members": members, "content": description,
    })
    return A._apply_project(it)


def team_upsert(scope, name, body, intent_id=None):
    A, I = _appliers()
    it = I.validate({
        "id": intent_id or "mcp-team", "target": "team", "op": "upsert",
        "scope": scope, "slug": name, "content": body,
    })
    return A._apply_team(it)


def goal_upsert(slug, why, area=None, title=None, horizon=None, success=None, intent_id=None):
    A, I = _appliers()
    it = I.validate({
        "id": intent_id or "mcp-goal", "target": "goal", "op": "upsert",
        "slug": slug, "title": title, "area": area, "horizon": horizon, "success": success,
        "content": why,
    })
    return A._apply_goal(it)


def area_upsert(slug, why, title=None, standard=None, objects=None, intent_id=None):
    A, I = _appliers()
    it = I.validate({
        "id": intent_id or "mcp-area", "target": "area", "op": "upsert",
        "slug": slug, "title": title, "standard": standard, "objects": objects,
        "content": why,
    })
    return A._apply_area(it)

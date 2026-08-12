"""Use cases for declaration writes."""


def _appliers():
    """Lazily wires up the appliers and ingress-validation modules. Returns (appliers module, ingress module)."""
    import appliers as A
    import ingress as I
    return A, I



def team_upsert(scope, name, body, intent_id=None):
    A, I = _appliers()
    it = I.validate({
        "id": intent_id or "mcp-team", "target": "team", "op": "upsert",
        "scope": scope, "slug": name, "content": body,
    })
    return A._apply_team(it)

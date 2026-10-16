"""Closed role and action catalogs used by pure authorization policy."""

from __future__ import annotations


ACTIONS = frozenset({
    "discover", "read", "create", "update", "delete", "execute",
    "approve", "share", "administer", "export",
})

ROLE_ACTIONS: dict[str, dict[str, frozenset[str]]] = {
    "tenant": {
        "owner": ACTIONS,
        "admin": ACTIONS,
        "member": frozenset({"discover", "read"}),
        "auditor": frozenset({"discover", "read", "export"}),
    },
    "principal": {
        "owner": ACTIONS,
    },
    "project": {
        "owner": ACTIONS,
        "editor": frozenset({
            "discover", "read", "create", "update", "delete", "execute",
            "approve", "share", "export",
        }),
        "contributor": frozenset({"discover", "read", "create", "update", "execute"}),
        "viewer": frozenset({"discover", "read"}),
    },
    "system": {
        "operator": ACTIONS,
    },
}


def role_is_valid(scope_kind: str, role: str) -> bool:
    return role in ROLE_ACTIONS.get(scope_kind, {})


def role_allows(scope_kind: str, role: str, action: str) -> bool:
    return action in ROLE_ACTIONS.get(scope_kind, {}).get(role, frozenset())


__all__ = ["ACTIONS", "ROLE_ACTIONS", "role_allows", "role_is_valid"]

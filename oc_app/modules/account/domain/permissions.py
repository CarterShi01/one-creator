"""Account's role-derived capability boundary.

Authorization owns the capability catalog and every assignment
(``oc_capability_assignment``); the permission catalog that the MCP Tool and
the HTTP route show is Authorization's. Account keeps only the role boundary
(``account.manage`` follows the owner role) and the capability ids that the
isolated, non-enforced test composition grants to every active Account.
"""

from __future__ import annotations

from collections.abc import Mapping


ACCOUNT_MANAGE = "account.manage"
#: The isolated test composition (``OC_AUTHORIZATION_ENFORCED=0``) grants these;
#: they mirror Authorization's catalog and go away with that test mode.
PERMISSION_IDS = frozenset({
    "team.govern", "team.optimize", "information.manage", "architecture.use",
})


def effective_permissions(account: Mapping[str, object]) -> frozenset[str]:
    permissions = set(PERMISSION_IDS)
    if account.get("role") == "owner":
        permissions.add(ACCOUNT_MANAGE)
    return frozenset(permissions)


__all__ = ["ACCOUNT_MANAGE", "PERMISSION_IDS", "effective_permissions"]

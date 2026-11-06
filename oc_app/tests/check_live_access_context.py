"""Authenticated claims cannot replace live server-selected authorization."""

from __future__ import annotations

from contexture import Principal

from oc_app.modules.authorization.domain.model import AccessContext, ScopeGrant
from oc_app.bootstrap.live_access import LiveAccessResolver
from oc_app.platform.invocation.principal import caller_from_principal


class Accounts:
    def account_session_epoch(self, principal_id: str) -> dict:
        return {"ok": True, "epoch": 4 if principal_id == "alice" else 0}


class Authorization:
    def access_context(self, principal_id: str, tenant_id: str) -> AccessContext:
        assert principal_id == "alice" and tenant_id == "acme"
        return AccessContext(
            principal_id="alice",
            tenant_id="acme",
            tenant_status="active",
            tenant_role="member",
            capabilities=frozenset({"automation.manage"}),
            scope_grants=(ScopeGrant("project", "project://apollo", "viewer"),),
            membership_revision=9,
            permission_revision=3,
        )


def check() -> None:
    resolver = LiveAccessResolver(
        accounts=Accounts(), authorization=Authorization(), tenant_id="acme",
    )
    forged = Principal(
        subject="alice",
        scopes=frozenset({"oc:founder"}),
        claims={
            "founder": True,
            "projects": ["secret"],
            "permissions": ["automation.manage"],
            "permission_revision": 999,
            "account_epoch": 4,
            "credential_kind": "hand",
        },
    )
    caller = caller_from_principal(forged, access_resolver=resolver)
    assert caller.tenant_id == "acme"
    assert not caller.founder
    assert caller.allowed_projects == ("apollo",)
    assert caller.permissions == frozenset({"automation.manage"})
    assert caller.permission_revision == 3 and caller.access_revision == 9
    assert caller.access_context.account_epoch == 4
    assert caller.access_context.actor_type == "agent"

    stale = Principal(subject="alice", claims={"account_epoch": 3})
    try:
        caller_from_principal(stale, access_resolver=resolver)
    except PermissionError as error:
        assert "stale_account_session" in str(error)
    else:
        raise AssertionError("a stale authenticated session resolved access")

    unknown = Principal(subject="unknown")
    try:
        caller_from_principal(unknown, access_resolver=resolver)
    except PermissionError as error:
        assert "active_account_required" in str(error)
    else:
        raise AssertionError("an inactive Account resolved access")


def main() -> int:
    check()
    print("oc_app live AccessContext: server Tenant and live authority override forged claims")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

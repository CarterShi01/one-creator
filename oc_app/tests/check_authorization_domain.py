"""Pure Authorization model and default-deny policy contracts."""

from __future__ import annotations

from oc_app.modules.authorization.domain.capabilities import (
    ACCOUNT_MANAGE,
    CAPABILITY_IDS,
    CATALOG_VERSION,
    RETIRED_CAPABILITY_IDS,
    normalize_overrides,
)
from oc_app.modules.authorization.domain.errors import AuthorizationError
from oc_app.modules.authorization.domain.model import (
    AccessContext,
    AccessRequest,
    CapabilityAssignment,
    ResourceScope,
    ScopeGrant,
)
from oc_app.modules.authorization.domain.policies import authorize


def check() -> None:
    assert CATALOG_VERSION == 5
    assert "team.optimize" in RETIRED_CAPABILITY_IDS and "team.optimize" not in CAPABILITY_IDS
    assert "assistant.use" in RETIRED_CAPABILITY_IDS
    assert "assistant.use" not in CAPABILITY_IDS
    assert normalize_overrides({"assistant.use": False}) == ()
    tenant = ResourceScope.tenant("acme")
    instance_tenant = ResourceScope.tenant("1" * 32)
    assert instance_tenant.scope_ref == "tenant://" + "1" * 32
    own = ResourceScope.principal("acme", "alice")
    project = ResourceScope.project("acme", "apollo")
    assert ResourceScope.project("acme", "algorithm_practice").scope_ref == \
        "project://algorithm_practice"
    assignment = CapabilityAssignment("acme", "alice", overrides=(("automation.manage", False),))
    capabilities = assignment.effective(tenant_role="owner")
    assert ACCOUNT_MANAGE in capabilities and "automation.manage" not in capabilities

    context = AccessContext(
        principal_id="alice",
        tenant_id="acme",
        tenant_status="active",
        tenant_role="member",
        capabilities=capabilities,
        scope_grants=(ScopeGrant("project", project.scope_ref, "viewer"),),
        membership_revision=7,
        permission_revision=3,
    )
    assert authorize(context, AccessRequest(own, "update", "memory.entry")).allowed
    assert authorize(context, AccessRequest(project, "read", "project.document")).allowed
    denied = authorize(context, AccessRequest(project, "update", "project.document"))
    assert not denied.allowed and denied.reason == "action_not_allowed"
    denied = authorize(context, AccessRequest(
        project, "read", "assistant.run", required_capability="automation.manage",
    ))
    assert not denied.allowed and denied.reason == "capability_required"
    denied = authorize(context, AccessRequest(
        ResourceScope.project("other", "apollo"), "read", "project.document",
    ))
    assert not denied.allowed and denied.reason == "tenant_mismatch"
    denied = authorize(context, AccessRequest(
        ResourceScope.principal("acme", "bob"), "read", "memory.entry",
    ))
    assert not denied.allowed and denied.reason == "scope_membership_required"

    legacy_account = ResourceScope.principal(
        "acme", "carter@accounts.one-creator.local",
    )
    assert legacy_account.scope_ref == "principal://carter@accounts.one-creator.local"

    suspended = AccessContext(
        "alice", "acme", "suspended", "owner", frozenset(), membership_revision=1,
        permission_revision=1,
    )
    assert authorize(suspended, AccessRequest(tenant, "read", "tenant.settings")).reason == "tenant_inactive"

    for invalid in (
        lambda: ResourceScope.project("Bad Tenant", "apollo"),
        lambda: ResourceScope("system", "system://oc", "acme"),
        lambda: AccessRequest(project, "unknown", "project.document"),
        lambda: CapabilityAssignment("acme", "alice", overrides=((ACCOUNT_MANAGE, True),)),
    ):
        try:
            invalid()
        except AuthorizationError:
            pass
        else:
            raise AssertionError("invalid authorization input was accepted")


def main() -> int:
    check()
    print("oc_app Authorization domain: scope, role, capability, and default-deny contracts pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

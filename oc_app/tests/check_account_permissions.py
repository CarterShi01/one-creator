"""One capability catalog (Authorization's) and Account's role-derived boundary."""

from __future__ import annotations

from oc_app.modules.account.domain import ACCOUNT_MANAGE, PERMISSION_IDS, effective_permissions
from oc_app.modules.account.adapters import users
from oc_app.modules.authorization.domain.capabilities import (
    CAPABILITY_IDS,
    RETIRED_CAPABILITY_IDS,
    catalog_projection,
    normalize_overrides,
)
from oc_app.modules.authorization.domain.errors import AuthorizationError
from oc_app.platform.invocation import PermissionRequired, require_permission

#: Capabilities no code checks; they left the catalog in round two (06-F18).
DEAD = {"schedule.manage", "automation.manage", "runtime.workbench", "runtime.infrastructure",
        "team.optimize"}


def check() -> None:
    catalog = catalog_projection()
    ids = [row["id"] for row in catalog["capabilities"]]
    assert len(ids) == len(set(ids)) == len(CAPABILITY_IDS)
    assert catalog["version"] == 5
    assert not DEAD & set(ids) and DEAD <= RETIRED_CAPABILITY_IDS
    assert "assistant.use" in RETIRED_CAPABILITY_IDS and "assistant.use" not in ids
    assert catalog["role_derived_capabilities"][0]["id"] == ACCOUNT_MANAGE
    assert catalog["role_derived_capabilities"][0]["delegable"] is False
    # Stored assignment rows may still name a retired capability: reads skip it.
    assert normalize_overrides({"automation.manage": False, "team.optimize": False,
                                "information.manage": False}) == (
        ("information.manage", False),
    )
    for value in ({"unknown.permission": True}, {ACCOUNT_MANAGE: True}, {"team.govern": "yes"}):
        try:
            normalize_overrides(value)
        except AuthorizationError:
            pass
        else:
            raise AssertionError(f"invalid override accepted: {value}")

    # The isolated test composition grants the same ids Authorization lists.
    assert PERMISSION_IDS == CAPABILITY_IDS
    assert effective_permissions({"role": "member"}) == PERMISSION_IDS
    assert effective_permissions({"role": "owner"}) == PERMISSION_IDS | {ACCOUNT_MANAGE}
    require_permission(PERMISSION_IDS, "team.govern")
    try:
        require_permission(PERMISSION_IDS, ACCOUNT_MANAGE)
    except PermissionRequired as error:
        assert error.permission == ACCOUNT_MANAGE
    else:
        raise AssertionError("a member received account.manage")


def check_store_boundaries() -> None:
    import tempfile
    from pathlib import Path
    from oc_app.tests.account_sql_fixture import account_store, bind

    with tempfile.TemporaryDirectory(prefix="oc-permission-store-") as directory:
        store = account_store(Path(directory) / 'oc.db')
        with bind(store):
            owner = users.ensure_owner("owner-a")["user"]
            try:
                users.invite_identity(
                    "owner-b", "owner-b@example.test", role="owner",
                )
            except users.UserStoreError as error:
                assert str(error) == "owner_role_is_not_delegable"
            else:
                raise AssertionError("normal invitation delegated account.manage")
            member = users.invite_identity("member-a", "member-a@example.test")["user"]
            # Account's retained permission columns are neither read nor written.
            for account in (owner, member, users.get("member-a")):
                assert not {"permission_profile", "permission_overrides", "permission_revision",
                            "effective_permissions"} & set(account), account
            assert not hasattr(users, "set_permissions")
            assert not hasattr(users, "permission_migration_report")


def main() -> int:
    check()
    check_store_boundaries()
    print("Account permissions: one Authorization catalog and the fixed owner gate pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

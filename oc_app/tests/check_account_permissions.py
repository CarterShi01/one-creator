"""Account capability catalog, Profile, override, and fixed owner permission."""

from __future__ import annotations

from oc_app.modules.account.domain import (
    ACCOUNT_MANAGE,
    FULL_COLLABORATOR,
    PERMISSION_IDS,
    RETIRED_PERMISSION_IDS,
    PermissionPolicyError,
    catalog_projection,
    effective_permissions,
    normalize_overrides,
    permission_projection,
)
from oc_app.modules.account.adapters import users
from oc_app.platform.invocation import PermissionRequired, require_permission


def check() -> None:
    catalog = catalog_projection()
    ids = [row["id"] for row in catalog["permissions"]]
    assert len(ids) == len(set(ids)) == len(PERMISSION_IDS)
    assert catalog["version"] == 3
    assert "assistant.use" in RETIRED_PERMISSION_IDS
    assert "assistant.use" not in ids
    assert catalog["fixed_permissions"][0]["id"] == ACCOUNT_MANAGE
    assert catalog["fixed_permissions"][0]["delegable"] is False

    member = {"role": "member"}
    owner = {"role": "owner"}
    assert effective_permissions(member) == PERMISSION_IDS
    assert effective_permissions(owner) == PERMISSION_IDS | {ACCOUNT_MANAGE}

    customized = {
        "role": "member",
        "permission_profile": FULL_COLLABORATOR,
        "permission_overrides": {"schedule.manage": False},
        "permission_revision": 3,
    }
    effective = effective_permissions(customized)
    assert "automation.manage" in effective and "schedule.manage" not in effective
    projection = permission_projection(customized)
    assert projection["permission_revision"] == 3
    assert projection["permission_overrides"] == {"schedule.manage": False}

    legacy = permission_projection({
        "role": "member",
        "permission_profile": FULL_COLLABORATOR,
        "permission_overrides": {"assistant.use": False},
    })
    assert legacy["permission_overrides"] == {}
    assert "assistant.use" not in legacy["effective_permissions"]

    require_permission(effective, "automation.manage")
    try:
        require_permission(effective, "schedule.manage")
    except PermissionRequired as error:
        assert error.permission == "schedule.manage"
    else:
        raise AssertionError("revoked permission was accepted")

    invalid = (
        {"unknown.permission": True},
        {ACCOUNT_MANAGE: True},
        {"automation.manage": "yes"},
    )
    for value in invalid:
        try:
            normalize_overrides(value)
        except PermissionPolicyError:
            pass
        else:
            raise AssertionError(f"invalid override accepted: {value}")

    try:
        effective_permissions({"role": "member", "permission_profile": "unknown"})
    except PermissionPolicyError:
        pass
    else:
        raise AssertionError("unknown profile was accepted")


def check_store_boundaries() -> None:
    import json
    import os
    import tempfile
    from pathlib import Path
    from unittest.mock import patch
    from oc_app.tests.account_sql_fixture import account_store, bind

    with tempfile.TemporaryDirectory(prefix="oc-permission-store-") as directory:
        store = account_store(Path(directory) / 'oc.db')
        with bind(store):
            users.ensure_owner("owner-a")
            try:
                users.invite_identity(
                    "owner-b", "owner-b@example.test", role="owner",
                )
            except users.UserStoreError as error:
                assert str(error) == "owner_role_is_not_delegable"
            else:
                raise AssertionError("normal invitation delegated account.manage")

            users.invite_identity("member-a", "member-a@example.test")
            try:
                users.set_permissions(
                    "member-a", FULL_COLLABORATOR, {"automation.manage": False}, None,
                )
            except users.UserStoreError as error:
                assert str(error) == "expected_permission_revision_required"
            else:
                raise AssertionError("permission update accepted a missing revision")

            # SQL writes always materialize permission fields; legacy-v1 conversion
            # is exercised by the independent owner-import regression.
            dry = users.permission_migration_report()
            assert dry["pending"] == 0 and dry["apply"] is False
            assert set(dry["users"][0]).isdisjoint({"password", "preferences", "code_hash"})
            applied = users.permission_migration_report(apply=True)
            assert applied["pending"] == 0 and applied["apply"] is True
            assert users.permission_migration_report()["pending"] == 0


def main() -> int:
    check()
    check_store_boundaries()
    print("Account permissions: catalog, Profile, overrides and fixed owner gate pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

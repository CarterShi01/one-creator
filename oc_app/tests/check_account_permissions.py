"""Account capability catalog, Profile, override, and fixed owner permission."""

from __future__ import annotations

from oc_app.modules.account.domain import (
    ACCOUNT_MANAGE,
    FULL_COLLABORATOR,
    PERMISSION_IDS,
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
    assert catalog["version"] == 1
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
    assert "assistant.use" in effective and "schedule.manage" not in effective
    projection = permission_projection(customized)
    assert projection["permission_revision"] == 3
    assert projection["permission_overrides"] == {"schedule.manage": False}

    require_permission(effective, "assistant.use")
    try:
        require_permission(effective, "schedule.manage")
    except PermissionRequired as error:
        assert error.permission == "schedule.manage"
    else:
        raise AssertionError("revoked permission was accepted")

    invalid = (
        {"unknown.permission": True},
        {ACCOUNT_MANAGE: True},
        {"assistant.use": "yes"},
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

    with tempfile.TemporaryDirectory(prefix="oc-permission-store-") as directory:
        with patch.dict(os.environ, {"OC_PLATFORM_ROOT": directory}, clear=True):
            users.ensure_owner("owner-a", plain="correct horse battery staple")
            try:
                users.invite("owner-b", role="owner")
            except users.UserStoreError as error:
                assert str(error) == "owner_role_is_not_delegable"
            else:
                raise AssertionError("normal invitation delegated account.manage")

            users.invite("member-a")
            try:
                users.set_permissions(
                    "member-a", FULL_COLLABORATOR, {"assistant.use": False}, None,
                )
            except users.UserStoreError as error:
                assert str(error) == "expected_permission_revision_required"
            else:
                raise AssertionError("permission update accepted a missing revision")

            ledger = Path(directory) / users.USERS_FILE
            document = json.loads(ledger.read_text(encoding="utf-8"))
            legacy = next(row for row in document["users"] if row["id"] == "member-a")
            for key in ("permission_profile", "permission_overrides", "permission_revision"):
                legacy.pop(key)
            ledger.write_text(json.dumps(document), encoding="utf-8")
            dry = users.permission_migration_report()
            assert dry["pending"] == 1 and dry["apply"] is False
            assert set(dry["users"][0]).isdisjoint({"password", "preferences", "code_hash"})
            applied = users.permission_migration_report(apply=True)
            assert applied["pending"] == 1 and applied["apply"] is True
            assert users.permission_migration_report()["pending"] == 0


def main() -> int:
    check()
    check_store_boundaries()
    print("Account permissions: catalog, Profile, overrides and fixed owner gate pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

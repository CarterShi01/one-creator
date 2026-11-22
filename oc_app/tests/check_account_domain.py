"""Native Account Role scope receipt."""

from __future__ import annotations

import asyncio
import os
import tempfile
from pathlib import Path

from contexture.core.model.system_api import SystemAPI
from contexture.server.application import compile_parts

from oc_app.bootstrap.services import OneCreatorChannels
from oc_app.capabilities.account import AccountRole
from oc_app.modules.account.adapters import users


async def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-account-domain-") as directory:
        from oc_app.tests.account_sql_fixture import account_store
        users = account_store(Path(directory) / 'object.db').adapter(__import__(
            'oc_app.modules.account.adapters.users', fromlist=['users']))
        prior = os.environ.get("OC_PLATFORM_ROOT")
        os.environ["OC_PLATFORM_ROOT"] = directory
        try:
            assert users.ensure_owner("carter")["ok"]
            channels = OneCreatorChannels(
                principal="carter", founder=True,
                goal_db_path=Path(directory) / "object.db",
            )
            api = SystemAPI(compile_parts(name="account", roots=(AccountRole,), channels=channels).disclosure)
            mine = await api.invoke_read_only("account/get-my-account")
            listed = await api.invoke_read_only("account/list-accounts")
            assert mine["account"]["id"] == "carter" and len(listed["users"]) == 1
            assert mine["account"]["effective_permissions"][-1] == "team.optimize"
            assert "account.manage" in mine["account"]["effective_permissions"]
            catalog = await api.invoke_read_only("account/permission-catalog")
            assert catalog["catalog"]["version"] == 3
            assert len(catalog["catalog"]["permissions"]) == 8
            assert "assistant.use" not in {
                item["id"] for item in catalog["catalog"]["permissions"]
            }
            epoch = await api.invoke_read_only("account/account-session-epoch", {"user_id": "carter"})
            assert epoch["epoch"] == 1
            invited = await api.invoke("account/invite-identity-account", {
                "user_id": "li-hua", "email": "li-hua@example.test", "display_name": "Li Hua",
            })
            assert invited["ok"] and invited["email"] == "li-hua@example.test"
            assert invited["user"]["status"] == "invited"
            assert "account.manage" not in invited["user"]["effective_permissions"]
            permissions = await api.invoke_read_only(
                "account/get-account-permissions", {"user_id": "li-hua"}
            )
            assert permissions["user"]["permission_revision"] == 1
            changed = await api.invoke(
                "account/set-account-permissions",
                {
                    "user_id": "li-hua",
                    "permission_profile": "full-collaborator",
                    "permission_overrides": {"automation.manage": False},
                    "expected_revision": 1,
                },
            )
            assert changed["ok"] and changed["changed"]
            assert changed["user"]["permission_revision"] == 2
            assert "automation.manage" not in changed["user"]["effective_permissions"]
            conflict = await api.invoke(
                "account/set-account-permissions",
                {
                    "user_id": "li-hua",
                    "permission_profile": "full-collaborator",
                    "permission_overrides": {},
                    "expected_revision": 1,
                },
            )
            assert conflict["error"] == "revision_conflict"
            assert conflict["current"]["permission_revision"] == 2
            suspended = await api.invoke("account/set-account-status", {"user_id": "li-hua", "status": "suspended"})
            revoked = await api.invoke("account/revoke-account-sessions", {"user_id": "li-hua"})
            assert suspended["user"]["status"] == "suspended" and revoked["user"]["session_epoch"] == 3
            assert invited.get("lifecycle_receipt") and changed.get("lifecycle_receipt")
            receipts = channels.audit_api.list_security_receipts(limit=20)["records"]
            account_receipts = [row for row in receipts if row["receipt_id"].startswith("account:")]
            assert len(account_receipts) == 4
            assert {row["actor"] for row in account_receipts} == {"carter"}
            assert all(row["target_refs"] == ["cockpit://account/li-hua"] for row in account_receipts)
            member = SystemAPI(compile_parts(name="account", roots=(AccountRole,), channels=OneCreatorChannels(
                principal="member", goal_db_path=Path(directory) / "object.db")).disclosure)
            member_catalog = await member.invoke_read_only("account/permission-catalog")
            assert member_catalog["ok"]
            own = await member.invoke_read_only("account/account-session-epoch", {"user_id": "member"})
            assert own["ok"]
            try:
                await member.invoke_read_only("account/account-session-epoch", {"user_id": "carter"})
            except Exception as error:
                assert "permission_required:account.manage" in str(error)
            else:
                raise AssertionError("non-manager read another account's session epoch")
            try:
                await member.invoke_read_only("account/list-accounts")
            except Exception as error:
                assert "permission_required:account.manage" in str(error)
            else:
                raise AssertionError("non-founder listed accounts")
            try:
                await member.invoke(
                    "account/set-account-permissions",
                    {
                        "user_id": "li-hua",
                        "permission_profile": "full-collaborator",
                        "permission_overrides": {},
                        "expected_revision": 2,
                    },
                )
            except Exception as error:
                assert "permission_required:account.manage" in str(error)
            else:
                raise AssertionError("non-founder changed account permissions")
        finally:
            if prior is None: os.environ.pop("OC_PLATFORM_ROOT", None)
            else: os.environ["OC_PLATFORM_ROOT"] = prior


def main() -> int:
    asyncio.run(check())
    print("oc_app Account: native self/founder read scope passes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

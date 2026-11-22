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
                authorization_enforced=True,
            )
            # Capabilities live only in Authorization (06-F16/F17): provision
            # the owner's tenant the way a first sign-in does.
            channels.access_admin_api.reconcile_account(channels.account_api.get_account("carter"))
            api = SystemAPI(compile_parts(name="account", roots=(AccountRole,), channels=channels).disclosure)
            mine = await api.invoke_read_only("account/get-my-account")
            listed = await api.invoke_read_only("account/list-accounts")
            assert mine["account"]["id"] == "carter" and len(listed["users"]) == 1
            # Account's retained permission columns are not shown any more.
            assert "effective_permissions" not in mine["account"]
            catalog = await api.invoke_read_only("account/permission-catalog")
            assert catalog["catalog"]["version"] == 4
            assert {item["id"] for item in catalog["catalog"]["capabilities"]} == {
                "team.govern", "team.optimize", "information.manage", "architecture.use",
            }
            epoch = await api.invoke_read_only("account/account-session-epoch", {"user_id": "carter"})
            assert epoch["epoch"] == 1
            invited = await api.invoke("account/invite-identity-account", {
                "user_id": "li-hua", "email": "li-hua@example.test", "display_name": "Li Hua",
            })
            assert invited["ok"] and invited["email"] == "li-hua@example.test"
            assert invited["user"]["status"] == "invited"
            permissions = await api.invoke_read_only(
                "account/get-account-permissions", {"user_id": "li-hua"}
            )
            assert "account.manage" not in permissions["user"]["effective_permissions"]
            revision = permissions["user"]["permission_revision"]
            changed = await api.invoke(
                "account/set-account-permissions",
                {
                    "user_id": "li-hua",
                    "permission_profile": "full-collaborator",
                    "permission_overrides": {"team.optimize": False},
                    "expected_revision": revision,
                },
            )
            assert changed["ok"] and changed["changed"]
            assert changed["user"]["permission_revision"] == revision + 1
            assert "team.optimize" not in changed["user"]["effective_permissions"]
            try:
                await api.invoke(
                    "account/set-account-permissions",
                    {
                        "user_id": "li-hua",
                        "permission_profile": "full-collaborator",
                        "permission_overrides": {},
                        "expected_revision": revision,
                    },
                )
            except Exception:
                pass  # Authorization refuses the stale revision (the Tool masks the reason)
            else:
                raise AssertionError("a stale permission revision was accepted")
            suspended = await api.invoke("account/set-account-status", {"user_id": "li-hua", "status": "suspended"})
            revoked = await api.invoke("account/revoke-account-sessions", {"user_id": "li-hua"})
            assert suspended["user"]["status"] == "suspended" and revoked["user"]["session_epoch"] == 3
            assert invited.get("lifecycle_receipt")
            receipts = channels.audit_api.list_security_receipts(limit=20)["records"]
            account_receipts = [row for row in receipts if row["receipt_id"].startswith("account:")]
            assert len(account_receipts) == 3
            assert {row["actor"] for row in account_receipts} == {"carter"}
            assert all(row["target_refs"] == ["cockpit://account/li-hua"] for row in account_receipts)
            member = SystemAPI(compile_parts(name="account", roots=(AccountRole,), channels=OneCreatorChannels(
                principal="member", goal_db_path=Path(directory) / "object.db",
                authorization_enforced=True)).disclosure)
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
                        "expected_revision": revision + 1,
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

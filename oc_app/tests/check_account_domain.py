"""Native Account Role scope receipt."""

from __future__ import annotations

import asyncio
import os
import tempfile

from contexture.core.model.system_api import SystemAPI
from contexture.server.application import compile_parts

from oc_app.bootstrap.services import OneCreatorChannels
from oc_app.capabilities.account import AccountRole
from oc_app.modules.account.adapters import users


async def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-account-domain-") as directory:
        prior = os.environ.get("OC_PLATFORM_ROOT")
        os.environ["OC_PLATFORM_ROOT"] = directory
        try:
            assert users.ensure_owner("carter", plain="correct horse battery staple")["ok"]
            channels = OneCreatorChannels(principal="carter", founder=True)
            api = SystemAPI(compile_parts(name="account", roots=(AccountRole,), channels=channels).disclosure)
            mine = await api.invoke_read_only("account/get-my-account")
            listed = await api.invoke_read_only("account/list-accounts")
            assert mine["account"]["id"] == "carter" and len(listed["users"]) == 1
            auth = await api.invoke_read_only("account/authenticate-account", {"user_id": "carter", "password": "correct horse battery staple"})
            epoch = await api.invoke_read_only("account/account-session-epoch", {"user_id": "carter"})
            assert auth["ok"] and auth["account"]["id"] == "carter" and epoch["epoch"] == 1
            invited = await api.invoke("account/invite-account", {"user_id": "li-hua", "display_name": "Li Hua"})
            assert invited["ok"] and invited.get("code") and invited["user"]["status"] == "invited"
            suspended = await api.invoke("account/set-account-status", {"user_id": "li-hua", "status": "suspended"})
            revoked = await api.invoke("account/revoke-account-sessions", {"user_id": "li-hua"})
            assert suspended["user"]["status"] == "suspended" and revoked["user"]["session_epoch"] == 3
            member = SystemAPI(compile_parts(name="account", roots=(AccountRole,), channels=OneCreatorChannels(principal="member")).disclosure)
            try:
                await member.invoke_read_only("account/list-accounts")
            except Exception as error:
                assert "founder role" in str(error)
            else:
                raise AssertionError("non-founder listed accounts")
        finally:
            if prior is None: os.environ.pop("OC_PLATFORM_ROOT", None)
            else: os.environ["OC_PLATFORM_ROOT"] = prior


def main() -> int:
    asyncio.run(check())
    print("oc_app Account: native self/founder read scope passes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

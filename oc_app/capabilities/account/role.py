"""Contexture Account capability declaration."""

from contexture import Role, Tool

from oc_app.capabilities.access import services
from oc_app.modules.account.api import AccountAPI, DEFAULT_IDENTITY_CLAIM_TTL_DAYS
from .sharing import SharingRole
from .change_operations import operation_tools


def _api(tool: Tool) -> AccountAPI:
    return services(tool).account_api


class GetMyAccount(Tool):
    def __init__(self) -> None:
        super().__init__(name="get-my-account", description="Read the authenticated caller's platform account.", read_only=True)

    async def invoke(self) -> dict:
        return _api(self).get_my_account()


class AccountSessionEpoch(Tool):
    def __init__(self) -> None:
        super().__init__(name="account-session-epoch", description="Read a platform account session epoch; unknown or inactive accounts return epoch zero.", read_only=True)

    async def invoke(self, user_id: str) -> dict:
        return _api(self).caller_session_epoch(user_id)


class MyProjects(Tool):
    def __init__(self) -> None:
        super().__init__(name="my-projects", description="Read the authenticated account's Project membership projection.", read_only=True)

    async def invoke(self) -> dict:
        return _api(self).my_projects()


class ListAccounts(Tool):
    def __init__(self) -> None:
        super().__init__(name="list-accounts", description="List platform accounts for an account.manage surface.", read_only=True)

    async def invoke(self) -> dict:
        return _api(self).list_accounts()


class InviteIdentityAccount(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="invite-identity-account",
            description="Invite a member by pre-authorizing their verified WorkOS email.",
        )

    async def invoke(
        self,
        user_id: str,
        email: str,
        *,
        display_name: str = "",
        role: str = "member",
        ttl_days: int = DEFAULT_IDENTITY_CLAIM_TTL_DAYS,
    ) -> dict:
        return _api(self).invite_identity_account(
            user_id, email, display_name, role, ttl_days,
        )


class SetAccountStatus(Tool):
    def __init__(self) -> None:
        super().__init__(name="set-account-status", description="Suspend or reactivate one platform account.")

    async def invoke(self, user_id: str, status: str) -> dict:
        return _api(self).set_account_status(user_id, status)


class RevokeAccountSessions(Tool):
    def __init__(self) -> None:
        super().__init__(name="revoke-account-sessions", description="Bump one account's session epoch to revoke its sessions.")

    async def invoke(self, user_id: str) -> dict:
        return _api(self).revoke_account_sessions(user_id)


class PermissionCatalog(Tool):
    def __init__(self) -> None:
        super().__init__(name="permission-catalog", description="Read the versioned product-capability permission catalog.", read_only=True)

    async def invoke(self) -> dict:
        return _api(self).permission_catalog()


class GetAccountPermissions(Tool):
    def __init__(self) -> None:
        super().__init__(name="get-account-permissions", description="Read one account's effective product capabilities for account administration.", read_only=True)

    async def invoke(self, user_id: str) -> dict:
        return _api(self).get_account_permissions(user_id)


class SetAccountPermissions(Tool):
    def __init__(self) -> None:
        super().__init__(name="set-account-permissions", description="Update one account's capability overrides with optimistic locking.")

    async def invoke(
        self,
        user_id: str,
        permission_profile: str,
        permission_overrides: dict[str, bool] | None,
        expected_revision: int,
    ) -> dict:
        return _api(self).set_account_permissions(
            user_id, permission_profile, permission_overrides, expected_revision
        )


class AccountRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="account",
            description="Manage accounts, admission, permissions and session revocation.",
            instructions=(
                "Account establishes request identity and credential lifecycle. Authorization "
                "resolves Tenant roles, capabilities and Project membership live per request."
            ),
            children=[SharingRole()],
            tools=[
                GetMyAccount(), AccountSessionEpoch(), MyProjects(),
                ListAccounts(), InviteIdentityAccount(), SetAccountStatus(),
                RevokeAccountSessions(),
                PermissionCatalog(), GetAccountPermissions(), SetAccountPermissions(),
                *operation_tools(),
            ],
        )


__all__ = ["AccountRole"]

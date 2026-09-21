"""Contexture Account capability declaration."""

from contexture import Role, Tool

from oc_app.capabilities.access import services
from oc_app.modules.account.api import AccountAPI, DEFAULT_INVITE_TTL_DAYS


def _api(tool: Tool) -> AccountAPI:
    return services(tool).account_api


class GetMyAccount(Tool):
    def __init__(self) -> None:
        super().__init__(name="get-my-account", description="Read the authenticated caller's platform account.", read_only=True)

    async def invoke(self) -> dict:
        return _api(self).get_my_account()


class AuthenticateAccount(Tool):
    def __init__(self) -> None:
        super().__init__(name="authenticate-account", description="Verify one platform account password and return its public account fact.", read_only=True)

    async def invoke(self, user_id: str, password: str) -> dict:
        # A read-only Tool must not update last_login_at. The dedicated login
        # Host records that observation after successful authentication.
        return _api(self).authenticate_account(user_id, password, record_login=False)


class AccountSessionEpoch(Tool):
    def __init__(self) -> None:
        super().__init__(name="account-session-epoch", description="Read a platform account session epoch; unknown or inactive accounts return epoch zero.", read_only=True)

    async def invoke(self, user_id: str) -> dict:
        return _api(self).account_session_epoch(user_id)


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


class InviteAccount(Tool):
    def __init__(self) -> None:
        super().__init__(name="invite-account", description="Create or resend a one-time platform account invite.")

    async def invoke(
        self,
        user_id: str,
        *,
        display_name: str = "",
        role: str = "member",
        ttl_days: int = DEFAULT_INVITE_TTL_DAYS,
    ) -> dict:
        return _api(self).invite_account(user_id, display_name, role, ttl_days)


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


class PendingPasswordResets(Tool):
    def __init__(self) -> None:
        super().__init__(name="pending-password-resets", description="List unexpired password-reset requests for account administration.", read_only=True)

    async def invoke(self) -> dict:
        return _api(self).pending_password_resets()


class IssuePasswordReset(Tool):
    def __init__(self) -> None:
        super().__init__(name="issue-password-reset", description="Issue a one-time password-reset grant for an active account.")

    async def invoke(self, user_id: str, ttl_minutes: int = 30) -> dict:
        return _api(self).issue_password_reset(user_id, ttl_minutes)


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
            description="Own platform account truth, session epoch, and admission credentials.",
            instructions=(
                "Account authentication establishes request identity. shared-team-v1 gives "
                "active human Accounts one business corpus; product operations use live permissions."
            ),
            tools=[
                GetMyAccount(), AuthenticateAccount(), AccountSessionEpoch(), MyProjects(),
                ListAccounts(), InviteAccount(), SetAccountStatus(), RevokeAccountSessions(),
                PendingPasswordResets(), IssuePasswordReset(),
                PermissionCatalog(), GetAccountPermissions(), SetAccountPermissions(),
            ],
        )


__all__ = ["AccountRole"]

"""Native Account read controllers with request-scoped identity checks."""

from contexture import Role, Tool

from ..infrastructure import users
from ...project.infrastructure import declarations as project_declarations


class GetMyAccount(Tool):
    def __init__(self) -> None:
        super().__init__(name="get-my-account", description="Read the authenticated caller's platform account.", read_only=True)

    async def invoke(self) -> dict:
        caller = self.channels.caller()
        account = users.get(caller.principal_id)
        return {"ok": account is not None, "principal": caller.principal_id, "account": account}


class AuthenticateAccount(Tool):
    """Credential check used only by a dedicated host login adapter.

    The Contexture application never mints browser sessions; it returns the
    public account fact and lets the public-facing host own cookie issuance.
    """
    def __init__(self) -> None:
        super().__init__(name="authenticate-account", description="Verify one platform account password and return its public account fact.", read_only=True)

    async def invoke(self, user_id: str, password: str) -> dict:
        account = users.authenticate(user_id, password)
        if account is None:
            return {"ok": False, "error": "bad_credentials"}
        users.touch_login(account["id"])
        return {"ok": True, "account": account}


class AccountSessionEpoch(Tool):
    """Non-enumerating epoch check for a host-signed browser session."""
    def __init__(self) -> None:
        super().__init__(name="account-session-epoch", description="Read a platform account session epoch; unknown or inactive accounts return epoch zero.", read_only=True)

    async def invoke(self, user_id: str) -> dict:
        account = users.get(user_id)
        if not account or account.get("status") != "active":
            return {"ok": True, "epoch": 0}
        return {"ok": True, "epoch": int(account.get("session_epoch", 1))}


class MyProjects(Tool):
    def __init__(self) -> None:
        super().__init__(name="my-projects", description="Read the authenticated account's Project membership projection.", read_only=True)

    async def invoke(self) -> dict:
        return {"ok": True, "projects": project_declarations.projects_for_member(self.channels.caller().principal_id)}


class ListAccounts(Tool):
    def __init__(self) -> None:
        super().__init__(name="list-accounts", description="List platform accounts for a founder-controlled private surface.", read_only=True)

    async def invoke(self) -> dict:
        if not self.channels.caller().founder:
            raise PermissionError("founder role is required to list platform accounts")
        return users.list_users()


def _founder(tool: Tool) -> None:
    if not tool.channels.caller().founder:
        raise PermissionError("founder role is required for account administration")


class InviteAccount(Tool):
    def __init__(self) -> None:
        super().__init__(name="invite-account", description="Create or resend a one-time platform account invite.")

    async def invoke(self, user_id: str, *, display_name: str = "", role: str = "member",
                     ttl_days: int = users.DEFAULT_INVITE_TTL_DAYS) -> dict:
        _founder(self)
        return users.invite(user_id, display_name, role, ttl_days)


class SetAccountStatus(Tool):
    def __init__(self) -> None:
        super().__init__(name="set-account-status", description="Suspend or reactivate one platform account.")

    async def invoke(self, user_id: str, status: str) -> dict:
        _founder(self)
        return users.set_status(user_id, status)


class RevokeAccountSessions(Tool):
    def __init__(self) -> None:
        super().__init__(name="revoke-account-sessions", description="Bump one account's session epoch to revoke its sessions.")

    async def invoke(self, user_id: str) -> dict:
        _founder(self)
        return users.revoke_sessions(user_id)


class AccountRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="account",
            description="Own platform account truth, session epoch, and admission credentials.",
            instructions="Account authentication is request identity; business project authorization remains in Project membership.",
            tools=[GetMyAccount(), AuthenticateAccount(), AccountSessionEpoch(), MyProjects(),
                   ListAccounts(), InviteAccount(), SetAccountStatus(),
                   RevokeAccountSessions()],
        )

"""PrincipalDirectory adapter over Account's public API only."""

from __future__ import annotations

from oc_app.modules.account.api import AccountAPI


class AccountPrincipalDirectory:
    def __init__(self, account_api: AccountAPI):
        self.account_api = account_api

    def principal_status(self, principal_id: str) -> str | None:
        account = self.account_api.get_account(principal_id)
        return None if account is None else str(account.get("status") or "") or None


__all__ = ["AccountPrincipalDirectory"]

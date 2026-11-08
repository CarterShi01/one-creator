"""Compose authenticated Account facts with live Authorization state."""

from __future__ import annotations

from dataclasses import replace

from contexture import Principal
from oc_app.modules.account.api import AccountAPI
from oc_app.modules.authorization.api import AuthorizationAPI
from oc_app.modules.authorization.domain.model import AccessContext


class LiveAccessResolver:
    """Resolve server-selected Tenant access; never trust authorization claims."""

    def __init__(self, *, accounts: AccountAPI, authorization: AuthorizationAPI,
                 tenant_id: str):
        self.accounts = accounts
        self.authorization = authorization
        self.tenant_id = str(tenant_id or "").strip()
        if not self.tenant_id:
            raise ValueError("a server-selected tenant id is required")

    def __call__(self, principal_id: str, principal: Principal) -> AccessContext:
        epoch = int(self.accounts.account_session_epoch(principal_id).get("epoch") or 0)
        if epoch < 1:
            raise PermissionError("active_account_required")
        hinted_epoch = principal.claims.get("account_epoch")
        if hinted_epoch is not None and hinted_epoch != epoch:
            raise PermissionError("stale_account_session")
        context = self.authorization.access_context(principal_id, self.tenant_id)
        credential_kind = str(principal.claims.get("credential_kind") or "account-session")
        actor_type = {
            "hand": "agent",
            "client": "device",
            "architecture": "agent",
            "oauth_mcp": "agent",
            "service": "service",
        }.get(credential_kind, "human")
        return replace(
            context,
            account_epoch=epoch,
            credential_kind=credential_kind,
            actor_type=actor_type,
        )


__all__ = ["LiveAccessResolver"]

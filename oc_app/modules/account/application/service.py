"""Concrete AccountAPI over explicit account, credential, and Project ports."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from oc_app.modules.project.api import ProjectAPI

from ..domain import AccountActor
from .ports import AccountStore, CredentialStore, SessionTokenIssuer


@dataclass(slots=True)
class AccountApplication:
    accounts: AccountStore
    credentials: CredentialStore
    project_api: ProjectAPI
    actor: Callable[[], AccountActor]
    session_tokens: SessionTokenIssuer

    def _founder(self) -> AccountActor:
        actor = self.actor()
        if not actor.founder:
            raise PermissionError("founder role is required for account administration")
        return actor

    def get_my_account(self) -> dict:
        actor = self.actor()
        account = self.accounts.get(actor.principal_id)
        return {"ok": account is not None, "principal": actor.principal_id, "account": account}

    def authenticate_account(
        self, user_id: str, password: str, *, record_login: bool = False
    ) -> dict:
        account = self.accounts.authenticate(user_id, password)
        if account is None:
            return {"ok": False, "error": "bad_credentials"}
        if record_login:
            self.accounts.touch_login(str(account["id"]))
        return {"ok": True, "account": account}

    def activate_account(self, code: str, password: str) -> dict:
        return self.accounts.activate(code, password)

    def account_session_epoch(self, user_id: str) -> dict:
        account = self.accounts.get(user_id)
        epoch = (
            int(account.get("session_epoch", 1))
            if account and account.get("status") == "active"
            else 0
        )
        return {"ok": True, "epoch": epoch}

    def my_projects(self) -> dict:
        principal = self.actor().principal_id
        projects = [
            str(project["slug"])
            for project in self.project_api.list_projects()["projects"]
            if principal in (project.get("members") or ())
        ]
        return {"ok": True, "projects": sorted(projects)}

    def list_accounts(self) -> dict:
        self._founder()
        return self.accounts.list_users()

    def invite_account(
        self,
        user_id: str,
        display_name: str = "",
        role: str = "member",
        ttl_days: int = 7,
    ) -> dict:
        self._founder()
        return self.accounts.invite(user_id, display_name, role, ttl_days)

    def set_account_status(self, user_id: str, status: str) -> dict:
        self._founder()
        return self.accounts.set_status(user_id, status)

    def revoke_account_sessions(self, user_id: str) -> dict:
        self._founder()
        return self.accounts.revoke_sessions(user_id)

    def get_cockpit_triage(self, owner: str) -> dict:
        """Read state for an owner already authenticated by Account HTTP."""
        return self.accounts.get_cockpit_triage(owner)

    def update_cockpit_triage(self, owner: str, operation: str, **facts: object) -> dict:
        """Apply an operation for an owner already bound by Account HTTP."""
        return self.accounts.update_cockpit_triage(owner, operation, **facts)

    def get_account(self, user_id: str) -> dict | None:
        return self.accounts.get(user_id)

    def public_admission(self) -> dict:
        return self.credentials.public_admission()

    def issue_credential(self, label: str, **facts: Any) -> dict:
        return self.credentials.issue(label, **facts)

    def list_credentials(self, owner: str) -> list[dict]:
        return self.credentials.list_for_owner(owner)

    def revoke_credential(self, label: str, *, owner: str,
                          kind: str | None = None) -> bool:
        return self.credentials.revoke(label, owner=owner, kind=kind)

    def issue_session(
        self, account: dict, *, secret: str, ttl_seconds: int
    ) -> str:
        return self.session_tokens.issue(
            account, secret=secret, ttl_seconds=ttl_seconds
        )


__all__ = ["AccountApplication"]

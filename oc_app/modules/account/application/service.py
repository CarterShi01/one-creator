"""Concrete AccountAPI over explicit account, credential, and Project ports."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from oc_app.modules.project.api import ProjectAPI
from oc_app.platform.invocation import require_permission
from oc_app.platform.change_emission import emit_change
from oc_app.platform.resource_changes import ChangePublisher

from ..domain import ACCOUNT_MANAGE, AccountActor
from .ports import (
    AccountStore, CredentialStore, DeviceAuthorizationStore, OAuthClientStore, SessionTokenIssuer,
)


@dataclass(slots=True)
class AccountApplication:
    accounts: AccountStore
    credentials: CredentialStore
    project_api: ProjectAPI
    actor: Callable[[], AccountActor]
    session_tokens: SessionTokenIssuer
    device_authorizations: DeviceAuthorizationStore
    audit: Callable[[dict], object] | None = None
    authorization_reconcile: Callable[[dict], dict] | None = None
    access_administration: Any | None = None
    changes: ChangePublisher | None = None
    #: Authorization's capability catalog, the only one (06-F16).
    capability_catalog: Callable[[], dict] | None = None
    #: OAuth clients: one per connected Agent (disconnect, rename).
    oauth_clients: OAuthClientStore | None = None
    #: Told after an Agent is disconnected (owner, client_id); Work drops its presence.
    agent_disconnected: Callable[[str, str], object] | None = None

    def _audit_lifecycle(
        self, actor: AccountActor, action: str, target: str, revision: int,
        *, owner_ref: str | None = None,
    ) -> object | None:
        if self.audit is None:
            return None
        return self.audit({
            "action": action, "actor": actor.principal_id,
            "target": target, "revision": int(revision),
            **({"owner_ref": owner_ref} if owner_ref is not None else {}),
        })

    def _with_lifecycle_receipt(
        self, result: dict, actor: AccountActor, action: str, target: str,
        *, owner_ref: str | None = None,
    ) -> dict:
        if result.get("ok") is not True:
            return result
        emit_change(self.changes, "account", f"principal://{target}", outcome=result)
        user = result.get("user") if isinstance(result.get("user"), dict) else {}
        revision_field = "permission_revision" if action == "permissions-updated" else "session_epoch"
        revision = int(user.get(revision_field) or 1)
        receipt = self._audit_lifecycle(
            actor, action, target, revision, owner_ref=owner_ref,
        )
        return {**result, **({"lifecycle_receipt": receipt} if receipt is not None else {})}

    def _account_manager(self) -> AccountActor:
        actor = self.actor()
        require_permission(actor.permissions, ACCOUNT_MANAGE)
        return actor

    def get_my_account(self) -> dict:
        actor = self.actor()
        account = self.accounts.get(actor.principal_id)
        return {"ok": account is not None, "principal": actor.principal_id, "account": account}

    def get_my_identity(self) -> dict | None:
        """Return only the current Account's safe human identity projection."""
        actor = self.actor()
        identities = self.accounts.list_identities(actor.principal_id)
        if not identities:
            return None
        current = max(
            identities,
            key=lambda item: str(item.get("last_login_at") or item.get("linked_at") or ""),
        )
        return {
            "email": str(current.get("email") or ""),
            "display_name": str(current.get("display_name") or ""),
        }

    def principal_exists(self, principal_ref: str) -> bool:
        """Internal owner-module port used by principal-addressed domains."""
        value = str(principal_ref or "").strip()
        if not value.startswith("principal://"):
            return False
        account = self.accounts.get(value.removeprefix("principal://"))
        return bool(account and account.get("status") == "active")

    def authenticate_identity(
        self, issuer: str, subject: str, email: str, display_name: str = "",
    ) -> dict:
        """Resolve a verified upstream identity to the local Account authority."""
        result = self.accounts.authenticate_identity(
            issuer, subject, email, display_name,
        )
        if result.get("ok") is True and self.authorization_reconcile is not None:
            self.authorization_reconcile(result["account"])
        return result

    def authorize_account_identity(
        self, user_id: str, email: str, ttl_days: int = 7,
    ) -> dict:
        actor = self._account_manager()
        result = self.accounts.authorize_identity(user_id, email, ttl_days)
        return self._with_lifecycle_receipt(
            result, actor, "identity-authorized", user_id,
        )

    def list_account_identities(self, user_id: str) -> list[dict]:
        self._account_manager()
        return self.accounts.list_identities(user_id)

    def unlink_account_identity(self, user_id: str, issuer: str) -> dict:
        actor = self._account_manager()
        result = self.accounts.unlink_identity(user_id, issuer)
        return self._with_lifecycle_receipt(
            result, actor, "identity-unlinked", user_id,
        )

    def account_session_epoch(self, user_id: str) -> dict:
        account = self.accounts.get(user_id)
        epoch = (
            int(account.get("session_epoch", 1))
            if account and account.get("status") == "active"
            else 0
        )
        return {"ok": True, "epoch": epoch}

    def caller_session_epoch(self, user_id: str) -> dict:
        """Read an epoch for the caller; another account's needs ``account.manage``."""
        actor = self.actor()
        if user_id != actor.principal_id:
            require_permission(actor.permissions, ACCOUNT_MANAGE)
        return self.account_session_epoch(user_id)

    def my_projects(self) -> dict:
        projects = [
            str(project["slug"])
            for project in self.project_api.list_projects()["projects"]
            if project.get("status") != "archived"
        ]
        return {"ok": True, "projects": sorted(projects)}

    def list_accounts(self) -> dict:
        self._account_manager()
        return self.accounts.list_users()

    def invite_identity_account(
        self,
        user_id: str,
        email: str,
        display_name: str = "",
        role: str = "member",
        ttl_days: int = 7,
    ) -> dict:
        actor = self._account_manager()
        result = self.accounts.invite_identity(
            user_id, email, display_name, role, ttl_days,
        )
        if result.get("ok") is True and self.authorization_reconcile is not None:
            self.authorization_reconcile(result["user"])
        return self._with_lifecycle_receipt(
            result, actor, "identity-member-invited", user_id,
        )

    def set_account_status(self, user_id: str, status: str) -> dict:
        actor = self._account_manager()
        if status == "suspended" and self.authorization_reconcile is not None:
            current = self.accounts.get(user_id)
            if current is not None:
                # Revoke access first.  A failed Account write can only leave
                # the identity more restricted and is safe to reconcile.
                self.authorization_reconcile({**current, "status": "suspended"})
        result = self.accounts.set_status(user_id, status)
        if (result.get("ok") is True and status != "suspended"
                and self.authorization_reconcile is not None):
            self.authorization_reconcile(result["user"])
        return self._with_lifecycle_receipt(result, actor, f"member-{status}", user_id)

    def revoke_account_sessions(self, user_id: str) -> dict:
        actor = self._account_manager()
        result = self.accounts.revoke_sessions(user_id)
        return self._with_lifecycle_receipt(result, actor, "sessions-revoked", user_id)

    def permission_catalog(self) -> dict:
        if self.capability_catalog is None:
            raise RuntimeError("authorization_unavailable")
        return {"ok": True, "catalog": self.capability_catalog()}

    def _access_administration(self) -> Any:
        # Capability assignments live only in Authorization (06-F17).
        if self.access_administration is None:
            raise RuntimeError("authorization_unavailable")
        return self.access_administration

    def get_account_permissions(self, user_id: str) -> dict:
        return self._access_administration().get_member(user_id)

    def set_account_permissions(
        self,
        user_id: str,
        permission_profile: str,
        permission_overrides: dict[str, bool] | None,
        expected_revision: int,
    ) -> dict:
        return self._access_administration().set_account_permissions(
            user_id, permission_profile, permission_overrides,
            expected_revision,
        )

    def list_account_credentials(self, user_id: str) -> list[dict]:
        self._account_manager()
        return self.credentials.list_for_owner(user_id)

    def revoke_account_credential(
        self, user_id: str, label: str, kind: str | None = None,
    ) -> dict:
        actor = self._account_manager()
        found = self.credentials.revoke(label, owner=user_id, kind=kind)
        result = {"ok": True, "user": {"permission_revision": 1}} if found else {
            "ok": False, "error": "not_found",
        }
        return self._with_lifecycle_receipt(
            result, actor, "credential-revoked", user_id,
        )

    def disconnect_agent(self, client_id: str) -> dict:
        """Cut one OAuth-connected Agent off: its access and refresh tokens stop working.

        Only the caller's own authorization from that client is revoked; the
        Account epoch, other Agents and devices are untouched.
        """
        if self.oauth_clients is None:
            raise RuntimeError("oauth_unavailable")
        owner = self.actor().principal_id
        result = self.oauth_clients.revoke_client(str(client_id or ""), owner=owner)
        if result.get("ok") is True:
            if self.agent_disconnected is not None:
                self.agent_disconnected(owner, result["client_id"])
            emit_change(self.changes, "account", f"principal://{owner}", outcome=result)
        return result

    def rename_agent(self, client_id: str, name: str) -> dict:
        """The name this person sees for one OAuth-connected Agent."""
        if self.oauth_clients is None:
            raise RuntimeError("oauth_unavailable")
        owner = self.actor().principal_id
        result = self.oauth_clients.rename_client(str(client_id or ""), owner=owner, name=name)
        if result.get("ok") is True:
            emit_change(self.changes, "account", f"principal://{owner}", outcome=result)
            emit_change(self.changes, "work", f"principal://{owner}")
        return result

    def get_account(self, user_id: str) -> dict | None:
        return self.accounts.get(user_id)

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

    def revoke_session(self, token: str, *, secret: str) -> bool:
        """Sign one browser/desktop session out without touching the epoch."""
        return self.session_tokens.revoke_session(token, secret=secret)

    def start_device_authorization(self, **facts: object) -> dict:
        return self.device_authorizations.start(**facts)

    def get_device_authorization(self, user_code: str) -> dict:
        return self.device_authorizations.get(user_code)

    def approve_device_authorization(self, user_code: str, *, owner: str) -> dict:
        account = self.accounts.get(owner)
        if account is None or account.get("status") != "active":
            return {"ok": False, "error": "not_found"}
        return self.device_authorizations.approve(user_code, owner=owner)

    def exchange_device_authorization(self, authorization_code: str,
                                      code_verifier: str) -> dict:
        def issue(row: dict) -> dict:
            owner = str(row["approved_by"])
            machine_ref = str(row["machine_ref"])
            credential = self.credentials.issue(
                client_credential_label(machine_ref), owner=owner, engine="client",
                kind="client", machine_ref=machine_ref,
            )
            project_hint = str(row.get("project_hint") or "")
            return {
                "ok": True,
                "principal_ref": f"principal://{owner}",
                "machine_ref": machine_ref,
                "agent": row["agent"],
                "project_hint": project_hint or None,
                # A device-provided Project hint is routing metadata only.
                # Live Project access is resolved after authentication by
                # Authorization; Account never signs it as authority.
                "project_match": None,
                "client_credential": credential["token"],
                "credential_label": credential["label"],
            }

        return self.device_authorizations.exchange(
            authorization_code, code_verifier, issue
        )

    def machine_enrolled(self, owner: str, machine_ref: str) -> bool:
        """Whether ``owner`` approved this Machine and its client credential is live.

        Device authorization rows are pruned after use, so the durable evidence
        is the client credential the approval issued.  Credentials issued before
        they recorded ``machine_ref`` are matched by their deterministic label.
        """
        who = str(owner or "").removeprefix("principal://")
        machine = str(machine_ref or "").strip()
        if not who or not machine.startswith("machine://"):
            return False
        legacy_label = client_credential_label(machine)
        now = datetime.now(timezone.utc)
        for row in self.credentials.list_for_owner(who):
            if row.get("kind") != "client" or row.get("revoked"):
                continue
            expires = row.get("expires_at")
            if expires and datetime.fromisoformat(str(expires).replace("Z", "+00:00")) <= now:
                continue
            recorded = row.get("machine_ref")
            if recorded == machine or (not recorded and row.get("label") == legacy_label):
                return True
        return False


def client_credential_label(machine_ref: str) -> str:
    """The client credential label device authorization issues for a Machine."""
    machine_id = str(machine_ref).removeprefix("machine://")
    return (machine_id[:40].rstrip("._-") or "machine") + "-client"


__all__ = ["AccountApplication", "client_credential_label"]

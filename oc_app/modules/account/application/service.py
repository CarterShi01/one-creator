"""Concrete AccountAPI over explicit account, credential, and Project ports."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from oc_app.modules.project.api import ProjectAPI
from oc_app.platform.invocation import require_permission

from ..domain import ACCOUNT_MANAGE, AccountActor, catalog_projection
from .ports import AccountStore, CredentialStore, DeviceAuthorizationStore, SessionTokenIssuer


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

    def principal_exists(self, principal_ref: str) -> bool:
        """Internal owner-module port used by principal-addressed domains."""
        value = str(principal_ref or "").strip()
        if not value.startswith("principal://"):
            return False
        account = self.accounts.get(value.removeprefix("principal://"))
        return bool(account and account.get("status") == "active")

    def authenticate_account(
        self, user_id: str, password: str, *, record_login: bool = False
    ) -> dict:
        account = self.accounts.authenticate(user_id, password)
        if account is None:
            return {"ok": False, "error": "bad_credentials"}
        if record_login:
            self.accounts.touch_login(str(account["id"]))
        return {"ok": True, "account": account}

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

    def activate_account(self, code: str, password: str) -> dict:
        result = self.accounts.activate(code, password)
        if result.get("ok") is True and self.authorization_reconcile is not None:
            self.authorization_reconcile(result["user"])
        return result

    def account_session_epoch(self, user_id: str) -> dict:
        account = self.accounts.get(user_id)
        epoch = (
            int(account.get("session_epoch", 1))
            if account and account.get("status") == "active"
            else 0
        )
        return {"ok": True, "epoch": epoch}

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

    def invite_account(
        self,
        user_id: str,
        display_name: str = "",
        role: str = "member",
        ttl_days: int = 7,
    ) -> dict:
        actor = self._account_manager()
        result = self.accounts.invite(user_id, display_name, role, ttl_days)
        if result.get("ok") is True and self.authorization_reconcile is not None:
            self.authorization_reconcile(result["user"])
        return self._with_lifecycle_receipt(result, actor, "member-invited", user_id)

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

    def request_password_reset(self, user_id: str) -> dict:
        return self.accounts.request_password_reset(user_id)

    def pending_password_resets(self) -> dict:
        self._account_manager()
        return self.accounts.pending_password_resets()

    def issue_password_reset(self, user_id: str, ttl_minutes: int = 30) -> dict:
        actor = self._account_manager()
        result = self.accounts.issue_password_reset(
            user_id, issued_by=actor.principal_id, ttl_minutes=ttl_minutes,
        )
        return self._with_lifecycle_receipt(result, actor, "password-reset-issued", user_id)

    def reset_password(self, code: str, password: str) -> dict:
        result = self.accounts.reset_password(code, password)
        target = str((result.get("user") or {}).get("id") or "unknown")
        return self._with_lifecycle_receipt(
            result,
            AccountActor(principal_id="recovery://password-reset"),
            "password-reset-completed",
            target,
            owner_ref=f"principal://{target}",
        )

    def owner_bootstrap_status(self, code: str) -> dict:
        return self.accounts.owner_bootstrap_status(code)

    def activate_owner_bootstrap(
        self, code: str, user_id: str, display_name: str, password: str,
    ) -> dict:
        result = self.accounts.activate_owner_bootstrap(
            code, user_id, display_name, password,
        )
        if result.get("ok") is True and self.authorization_reconcile is not None:
            self.authorization_reconcile(result["user"])
        return self._with_lifecycle_receipt(
            result,
            AccountActor(principal_id="bootstrap://install-session"),
            "owner-bootstrapped",
            user_id,
            owner_ref=f"principal://{user_id}",
        )

    def permission_catalog(self) -> dict:
        return {"ok": True, "catalog": catalog_projection()}

    def get_account_permissions(self, user_id: str) -> dict:
        if self.access_administration is not None:
            return self.access_administration.get_member(user_id)
        self._account_manager()
        account = self.accounts.get(user_id)
        if account is None:
            return {"ok": False, "error": "not_found"}
        return {"ok": True, "user": account}

    def set_account_permissions(
        self,
        user_id: str,
        permission_profile: str,
        permission_overrides: dict[str, bool] | None,
        expected_revision: int,
    ) -> dict:
        if self.access_administration is not None:
            return self.access_administration.set_account_permissions(
                user_id, permission_profile, permission_overrides,
                expected_revision,
            )
        actor = self._account_manager()
        result = self.accounts.set_permissions(
            user_id,
            permission_profile,
            permission_overrides,
            expected_revision,
        )
        if result.get("changed") is not True:
            return result
        return self._with_lifecycle_receipt(
            result, actor, "permissions-updated", user_id,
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

"""Account-owned, stateless browser/bootstrap session credentials."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from dataclasses import dataclass

from contexture import Principal
from oc_app.modules.project.api import ProjectAPI

from . import users


def configure_project_api(api: ProjectAPI) -> None:
    raise RuntimeError('inject ProjectAPI into AccountStore; global configuration is retired')


PREFIX = "oc1"
DEFAULT_TTL_SECONDS = 12 * 60 * 60
MAX_TTL_SECONDS = 7 * 24 * 60 * 60


def _b64(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def _unb64(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def secret_from_environment() -> str:
    return os.environ.get("OC_ACCOUNT_SESSION_SECRET", "").strip()


def ttl_from_environment() -> int:
    raw = os.environ.get("OC_ACCOUNT_SESSION_TTL_SECONDS", str(DEFAULT_TTL_SECONDS))
    try:
        value = int(raw)
    except ValueError as error:
        raise RuntimeError("OC_ACCOUNT_SESSION_TTL_SECONDS must be an integer") from error
    if value < 60 or value > MAX_TTL_SECONDS:
        raise RuntimeError(
            f"OC_ACCOUNT_SESSION_TTL_SECONDS must be between 60 and {MAX_TTL_SECONDS}"
        )
    return value


def _key(secret: str) -> bytes:
    if len(secret.encode("utf-8")) < 32:
        raise RuntimeError("OC_ACCOUNT_SESSION_SECRET must contain at least 32 bytes")
    return hashlib.sha256(secret.encode("utf-8")).digest()


def validate_secret(secret: str) -> None:
    """Fail during process startup when session signing is misconfigured."""

    _key(secret)


def _signature(payload: str, secret: str) -> str:
    return _b64(hmac.new(_key(secret), payload.encode("ascii"), hashlib.sha256).digest())


def issue(account: dict, *, secret: str, ttl_seconds: int, now: int | None = None) -> str:
    """Issue one opaque-to-the-browser session bound to Account's epoch."""

    subject = str(account.get("id") or "")
    role = str(account.get("role") or "")
    epoch = account.get("session_epoch")
    if not subject or role not in users.ROLES or not isinstance(epoch, int):
        raise ValueError("an active Account projection is required")
    issued = int(time.time() if now is None else now)
    body = {
        "v": 1,
        "sub": subject,
        "role": role,
        "epoch": epoch,
        "permission_revision": int(account.get("permission_revision", 1)),
        "iat": issued,
        "exp": issued + int(ttl_seconds),
        "jti": secrets.token_urlsafe(12),
    }
    payload = _b64(json.dumps(body, sort_keys=True, separators=(",", ":")).encode())
    return f"{PREFIX}.{payload}.{_signature(payload, secret)}"


def verify(token: str, *, secret: str, now: int | None = None, project_api=None) -> Principal | None:
    """Verify signature, expiry, live Account status, role and session epoch."""

    try:
        prefix, payload, supplied = str(token or "").split(".", 2)
    except ValueError:
        return None
    if prefix != PREFIX or not payload or not supplied:
        return None
    try:
        expected = _signature(payload, secret)
    except RuntimeError:
        return None
    if not hmac.compare_digest(expected, supplied):
        return None
    try:
        claims = json.loads(_unb64(payload))
    except (ValueError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    if not isinstance(claims, dict) or claims.get("v") != 1:
        return None
    subject = claims.get("sub")
    role = claims.get("role")
    epoch = claims.get("epoch")
    issued = claims.get("iat")
    expires = claims.get("exp")
    if not isinstance(subject, str) or role not in users.ROLES:
        return None
    if not all(isinstance(value, int) for value in (epoch, issued, expires)):
        return None
    current = int(time.time() if now is None else now)
    if issued > current + 60 or expires <= current or expires - issued > MAX_TTL_SECONDS:
        return None
    account = users.get(subject)
    if not account or account.get("status") != "active":
        return None
    if account.get("role") != role or int(account.get("session_epoch", 0)) != epoch:
        return None
    founder = role == "owner"
    from .sql_store import current
    api = current().projects(project_api)
    if api is None:
        return None
    allowed_projects = tuple(sorted(
        str(project["slug"])
        for project in api.list_projects()["projects"]
        if project.get("status") != "archived"
    ))
    return Principal(
        subject=subject,
        client_id="oc-cockpit-panel",
        scopes=frozenset({"oc:founder"} if founder else ()),
        claims={
            "founder": founder,
            "projects": allowed_projects,
            "roles": ("founder" if founder else "partner",),
            "session_epoch": epoch,
            "permissions": tuple(account.get("effective_permissions") or ()),
            "permission_revision": int(account.get("permission_revision", 1)),
            "credential_kind": "account_session",
        },
    )


@dataclass(frozen=True, slots=True)
class AccountSessionTokenVerifier:
    secret: str
    store: object
    project_api: object | None = None

    def __post_init__(self):
        object.__setattr__(self, 'project_api', self.store.projects(self.project_api))

    async def verify(self, token: str) -> Principal | None:
        with self.store.authentication_read():
            return verify(token, secret=self.secret, project_api=self.project_api)


@dataclass(frozen=True, slots=True)
class CompositeTokenVerifier:
    verifiers: tuple[object, ...]

    async def verify(self, token: str) -> Principal | None:
        for verifier in self.verifiers:
            principal = await verifier.verify(token)  # type: ignore[attr-defined]
            if principal is not None:
                return principal
            if isinstance(verifier, AccountSessionTokenVerifier) and str(token).startswith('oc1.'):
                return None
            from .credentials import AccountCredentialTokenVerifier
            if isinstance(verifier, AccountCredentialTokenVerifier) and (
                str(token).startswith('oc_') or verifier.owns(token)
            ):
                return None
        return None


__all__ = [
    "AccountSessionTokenVerifier",
    "CompositeTokenVerifier",
    "DEFAULT_TTL_SECONDS",
    "issue",
    "configure_project_api",
    "secret_from_environment",
    "ttl_from_environment",
    "validate_secret",
    "verify",
]

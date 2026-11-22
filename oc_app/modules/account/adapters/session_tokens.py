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
from . import users


def configure_project_api(api: object) -> None:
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
    """Issue one opaque-to-the-browser AuthN session bound to Account's epoch.

    Tenant roles, capabilities and Project membership deliberately do not
    enter this token.  They are resolved live by Authorization per request.
    """

    subject = str(account.get("id") or "")
    epoch = account.get("session_epoch")
    if not subject or not isinstance(epoch, int):
        raise ValueError("an active Account projection is required")
    issued = int(time.time() if now is None else now)
    body = {
        "v": 2,
        "sub": subject,
        "epoch": epoch,
        "iat": issued,
        "exp": issued + int(ttl_seconds),
        "jti": secrets.token_urlsafe(12),
    }
    payload = _b64(json.dumps(body, sort_keys=True, separators=(",", ":")).encode())
    return f"{PREFIX}.{payload}.{_signature(payload, secret)}"


def _signed_claims(token: str, secret: str) -> dict | None:
    """Return the claims of a correctly signed token (no expiry or Account check)."""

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
    if not isinstance(claims, dict) or claims.get("v") not in {1, 2}:
        return None
    return claims


def _revoked(jti: object) -> bool:
    if not isinstance(jti, str) or not jti:
        return False
    from .sql_store import current
    with current()._read() as connection:
        return connection.execute(
            "SELECT 1 FROM oc_account_session_revocation WHERE jti=?", (jti,),
        ).fetchone() is not None


def revoke_session(token: str, *, secret: str, now: int | None = None) -> bool:
    """Sign one session out: record its id until the token would expire anyway.

    Only this token stops working. The Account epoch is unchanged, so the
    person's other sessions and every Agent credential keep working. A token
    without an id (issued before ids existed) cannot be recorded; it expires
    on its own within the session lifetime.
    """

    claims = _signed_claims(token, secret)
    if claims is None:
        return False
    jti, subject, expires = claims.get("jti"), claims.get("sub"), claims.get("exp")
    if not isinstance(jti, str) or not jti or not isinstance(subject, str) \
            or not isinstance(expires, int):
        return False
    current_time = int(time.time() if now is None else now)
    from .sql_store import current
    connection = current().connection
    connection.execute("DELETE FROM oc_account_session_revocation WHERE expires_at<=?",
                       (current_time,))
    if expires <= current_time:
        return False
    connection.execute(
        "INSERT OR IGNORE INTO oc_account_session_revocation(jti,user_id,revoked_at,expires_at)"
        " VALUES (?,?,?,?)", (jti, subject, current_time, expires),
    )
    return True


def verify(token: str, *, secret: str, now: int | None = None, project_api=None) -> Principal | None:
    """Verify signature, expiry, sign-out, live Account status and session epoch."""

    claims = _signed_claims(token, secret)
    if claims is None:
        return None
    subject = claims.get("sub")
    epoch = claims.get("epoch")
    issued = claims.get("iat")
    expires = claims.get("exp")
    if not isinstance(subject, str):
        return None
    if not all(isinstance(value, int) for value in (epoch, issued, expires)):
        return None
    current = int(time.time() if now is None else now)
    if issued > current + 60 or expires <= current or expires - issued > MAX_TTL_SECONDS:
        return None
    account = users.get(subject)
    if not account or account.get("status") != "active":
        return None
    # v1 tokens carried Account's bootstrap role.  Continue accepting them
    # during the bounded rollout, but never project that claim as authority.
    if claims.get("v") == 1 and claims.get("role") != account.get("role"):
        return None
    if int(account.get("session_epoch", 0)) != epoch:
        return None
    if _revoked(claims.get("jti")):
        return None
    principal_scopes: frozenset[str] = frozenset()
    principal_claims: dict[str, object] = {
        "account_epoch": epoch,
        "session_epoch": epoch,
        "credential_kind": "account_session",
    }
    if os.environ.get("OC_AUTHORIZATION_ENFORCED") == "0":
        # Explicit rollback/test mode resolves the deprecated projection from
        # live server stores.  These facts are never present in the signed
        # token and production hosts default to Authorization.
        from .sql_store import current
        founder = account.get("role") == "owner"
        api = current().projects(project_api)
        projects = tuple(sorted(
            str(row["slug"])
            for row in (api.list_projects()["projects"] if api is not None else ())
            if row.get("status") != "archived"
        ))
        principal_scopes = frozenset({"oc:founder"} if founder else ())
        principal_claims.update({
            "founder": founder,
            "projects": projects,
            "permissions": tuple(account.get("effective_permissions") or ()),
            "permission_revision": int(account.get("permission_revision", 1)),
        })
    return Principal(
        subject=subject,
        client_id="oc-cockpit-panel",
        scopes=principal_scopes,
        claims=principal_claims,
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
    "revoke_session",
    "secret_from_environment",
    "ttl_from_environment",
    "validate_secret",
    "verify",
]

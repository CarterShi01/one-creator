"""Transport-neutral bearer authentication shared by OC App hosts."""

from __future__ import annotations

import hmac

from contexture import Principal
from contexture.server import Auth
from contexture.web import WebRequest


#: Browser session cookie written by the OC App session surface.  It only
#: ever carries an Account-issued ``oc1.`` session token.
SESSION_COOKIE = "oc_session"
SESSION_TOKEN_PREFIX = "oc1."
#: Credential kinds that act as the human Account itself: the browser cookie
#: session and a per-device desktop application session.
HUMAN_SESSION_KINDS = frozenset({"account_session", "app_session"})


def cookie_value(header: str | None, name: str) -> str | None:
    """Return one cookie value from a raw ``Cookie`` header."""

    for part in str(header or "").split(";"):
        key, separator, value = part.partition("=")
        if separator and key.strip() == name:
            return value.strip() or None
    return None


def bearer_token(request: WebRequest) -> str | None:
    """Return the explicit ``Authorization: Bearer`` credential, if any."""

    supplied = request.headers.get("authorization", "")
    scheme, separator, token = supplied.partition(" ")
    if not separator or not hmac.compare_digest(scheme.lower(), "bearer"):
        return None
    return token.strip() or None


def session_cookie_token(request: WebRequest) -> str | None:
    """Return the browser session cookie when it has the session token shape."""

    token = cookie_value(request.headers.get("cookie"), SESSION_COOKIE)
    if token is None or not token.startswith(SESSION_TOKEN_PREFIX):
        return None
    return token


def request_credential(request: WebRequest) -> tuple[str | None, bool]:
    """Return ``(credential, from_cookie)`` with the explicit header preferred."""

    explicit = bearer_token(request)
    if explicit is not None:
        return explicit, False
    if request.headers.get("authorization"):
        # A malformed explicit Authorization header never falls back to the
        # ambient browser cookie.
        return None, False
    cookie = session_cookie_token(request)
    return cookie, cookie is not None


class BearerAuthenticator:
    """Use the same business verifier and door scopes as the MCP surface.

    Browsers authenticate with the ``oc_session`` cookie; every other client
    sends ``Authorization: Bearer``.  The cookie is accepted only for an
    Account browser session, so an ambient cookie can never carry a Hand,
    machine, OAuth or application credential.
    """

    def __init__(self, auth: Auth | None) -> None:
        self.auth = auth

    async def __call__(self, request: WebRequest) -> Principal | None:
        if self.auth is None:
            # REST is a machine/browser control surface.  Unlike a loopback
            # MCP development listener it never silently becomes anonymous.
            return None
        token, from_cookie = request_credential(request)
        if not token:
            return None
        return await self.verify_token(token, from_cookie=from_cookie)

    async def verify_token(self, token: str, *, from_cookie: bool = False) -> Principal | None:
        if self.auth is None or not token:
            return None
        principal = await self.auth.verifier.verify(token)
        if principal is None:
            return None
        if from_cookie and principal.claims.get("credential_kind") != "account_session":
            return None
        if not set(self.auth.required_scopes).issubset(principal.scopes):
            return None
        return principal


class CredentialKindAuthenticator:
    """Restrict one protocol surface after shared bearer verification."""

    def __init__(self, authenticate: BearerAuthenticator, *, denied: frozenset[str]) -> None:
        self.authenticate = authenticate
        self.denied = denied

    @property
    def auth(self) -> Auth | None:
        return self.authenticate.auth

    async def __call__(self, request: WebRequest) -> Principal | None:
        principal = await self.authenticate(request)
        if principal is None:
            return None
        kind = str(principal.claims.get("credential_kind") or "")
        if principal.claims.get("contexture_select") is not None:
            # A credential bound to part of the MCP surface (the router seat)
            # has no business on the general HTTP routes.
            return None
        return None if kind in self.denied else principal


__all__ = [
    "BearerAuthenticator", "CredentialKindAuthenticator", "HUMAN_SESSION_KINDS", "SESSION_COOKIE",
    "bearer_token", "cookie_value", "request_credential", "session_cookie_token",
]

"""Transport-neutral bearer authentication shared by OC App hosts."""

from __future__ import annotations

import hmac

from contexture import Principal
from contexture.server import Auth
from contexture.web import WebRequest


class BearerAuthenticator:
    """Use the same business verifier and door scopes as the MCP surface."""

    def __init__(self, auth: Auth | None) -> None:
        self.auth = auth

    async def __call__(self, request: WebRequest) -> Principal | None:
        if self.auth is None:
            # REST is a machine/browser control surface.  Unlike a loopback
            # MCP development listener it never silently becomes anonymous.
            return None
        supplied = request.headers.get("authorization", "")
        scheme, separator, token = supplied.partition(" ")
        if not separator or not hmac.compare_digest(scheme.lower(), "bearer"):
            return None
        token = token.strip()
        if not token:
            return None
        principal = await self.auth.verifier.verify(token)
        if principal is None:
            return None
        if not set(self.auth.required_scopes).issubset(principal.scopes):
            return None
        return principal


class CredentialKindAuthenticator:
    """Restrict one protocol surface after shared bearer verification."""

    def __init__(self, authenticate: BearerAuthenticator, *, denied: frozenset[str]) -> None:
        self.authenticate = authenticate
        self.denied = denied

    async def __call__(self, request: WebRequest) -> Principal | None:
        principal = await self.authenticate(request)
        if principal is None:
            return None
        kind = str(principal.claims.get("credential_kind") or "")
        return None if kind in self.denied else principal


__all__ = ["BearerAuthenticator", "CredentialKindAuthenticator"]

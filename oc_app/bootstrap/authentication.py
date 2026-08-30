"""Compose deployment authentication without leaking Account adapters into Hosts."""

from __future__ import annotations

import importlib
import json
import os
from typing import Any

from contexture import Principal
from contexture.server import Auth, TokenVerifier

from ..modules.account.adapters.credentials import (
    AccountCredentialTokenVerifier,
    credentials_configured,
)
from ..modules.account.adapters.session_tokens import (
    AccountSessionTokenVerifier,
    CompositeTokenVerifier,
    secret_from_environment,
    validate_secret,
)


class EnvironmentTokenVerifier(TokenVerifier):
    """Deployment adapter for explicitly provisioned migration tokens."""

    async def verify(self, token: str):
        try:
            entries = json.loads(os.environ.get("OC_APP_TOKENS_JSON", "{}"))
        except json.JSONDecodeError:
            return None
        value = entries.get(token) if isinstance(entries, dict) else None
        if isinstance(value, str):
            return Principal(subject=value)
        if isinstance(value, dict) and str(value.get("subject") or value.get("client_id") or ""):
            return Principal(
                subject=str(value.get("subject") or ""),
                client_id=str(value.get("client_id") or "") or None,
                scopes=frozenset(value.get("scopes") or ()),
                claims=dict(value.get("claims") or {}),
            )
        return None


def configured_auth(*, issuer: str, resource: str) -> Auth | None:
    """Build the one verifier chain used by every served interface."""

    spec = os.environ.get("OC_APP_TOKEN_VERIFIER", "").strip()
    migration_verifier: TokenVerifier | None = None
    if spec:
        module_name, separator, attribute = spec.partition(":")
        if not separator or not module_name or not attribute:
            raise RuntimeError("OC_APP_TOKEN_VERIFIER must be module:attribute")
        value: Any = getattr(importlib.import_module(module_name), attribute)
        if isinstance(value, type) or callable(value) and not isinstance(value, TokenVerifier):
            value = value()
        if not isinstance(value, TokenVerifier):
            raise TypeError("configured token verifier does not implement async verify(token)")
        migration_verifier = value
    # Account owns issued credentials.  Environment entries are a migration
    # fallback and must not shadow a token already registered in the Account
    # ledger with its authoritative credential kind and live project scope.
    verifiers: list[TokenVerifier] = []
    session_secret = secret_from_environment()
    if session_secret:
        validate_secret(session_secret)
        verifiers.append(AccountSessionTokenVerifier(session_secret))
    if credentials_configured():
        verifiers.append(AccountCredentialTokenVerifier())
    if migration_verifier is not None:
        verifiers.append(migration_verifier)
    if not verifiers:
        return None
    if not issuer or not resource:
        raise RuntimeError(
            "authenticated OC App serving needs OC_APP_AUTH_ISSUER and OC_APP_AUTH_RESOURCE"
        )
    verifier = verifiers[0] if len(verifiers) == 1 else CompositeTokenVerifier(tuple(verifiers))
    return Auth(verifier=verifier, issuer=issuer, resource=resource)


__all__ = ["EnvironmentTokenVerifier", "configured_auth"]

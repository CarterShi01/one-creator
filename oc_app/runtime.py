"""Native Contexture runtime entry point for the OC business application.

There is intentionally no business gateway here.  This module only supplies
transport and authentication options to Contexture; Role registration remains
in :mod:`oc_app.app`, and authorization remains in application policies.
"""

from __future__ import annotations

import importlib
import json
import os
from typing import Any

from contexture.server import Auth, ContextureOptions, TokenVerifier, configure_logging

from .domains.account.session_tokens import (
    AccountSessionTokenVerifier,
    CompositeTokenVerifier,
    secret_from_environment,
    validate_secret,
)
from .domains.account.infrastructure.credentials import AccountCredentialTokenVerifier
from .http.application import create_application


class EnvironmentTokenVerifier(TokenVerifier):
    """Small deployment verifier for explicitly provisioned OC access tokens.

    The mapping is supplied as ``OC_APP_TOKENS_JSON``: token -> principal
    object (or subject string).  It is a migration-time deployment adapter,
    not an account store or token minting mechanism; production secret custody
    remains outside the application and may replace it with another configured
    ``TokenVerifier``.
    """

    async def verify(self, token: str):
        try:
            entries = json.loads(os.environ.get("OC_APP_TOKENS_JSON", "{}"))
        except json.JSONDecodeError:
            return None
        value = entries.get(token) if isinstance(entries, dict) else None
        if isinstance(value, str):
            return __import__("contexture").Principal(subject=value)
        if isinstance(value, dict) and str(value.get("subject") or value.get("client_id") or ""):
            return __import__("contexture").Principal(subject=str(value.get("subject") or ""),
                                                        client_id=str(value.get("client_id") or "") or None,
                                                        scopes=frozenset(value.get("scopes") or ()),
                                                        claims=dict(value.get("claims") or {}))
        return None


def _csv(name: str) -> tuple[str, ...]:
    return tuple(value.strip() for value in os.environ.get(name, "").split(",") if value.strip())


def _configured_verifier() -> TokenVerifier | None:
    """Load an explicitly configured verifier factory or instance.

    ``OC_APP_TOKEN_VERIFIER`` has the form ``package.module:attribute``.  The
    attribute may be a TokenVerifier instance, a class, or a zero-argument
    factory.  Keeping this plug explicit prevents this application from
    minting credentials or retaining Brain's account bridge.
    """

    spec = os.environ.get("OC_APP_TOKEN_VERIFIER", "").strip()
    verifiers: list[TokenVerifier] = []
    if spec:
        module_name, separator, attribute = spec.partition(":")
        if not separator or not module_name or not attribute:
            raise RuntimeError("OC_APP_TOKEN_VERIFIER must be module:attribute")
        value: Any = getattr(importlib.import_module(module_name), attribute)
        if isinstance(value, type) or callable(value) and not isinstance(value, TokenVerifier):
            value = value()
        if not isinstance(value, TokenVerifier):
            raise TypeError("configured token verifier does not implement async verify(token)")
        verifiers.append(value)
    session_secret = secret_from_environment()
    if session_secret:
        # Validate secret shape during startup rather than after a successful
        # password check, when returning 500 would strand a real user.
        validate_secret(session_secret)
        verifiers.append(AccountSessionTokenVerifier(session_secret))
    # Account is the sole authority for installed Hand, Runner and temporary
    # bootstrap credentials.  The verifier itself fails closed when the
    # deployment has not configured Account storage yet.
    if any(os.environ.get(name, "").strip() for name in (
        "OC_ACCOUNT_CREDENTIAL_LEDGER", "OC_PLATFORM_ROOT", "OC_STORAGE_ROOT",
    )):
        verifiers.append(AccountCredentialTokenVerifier())
    if not verifiers:
        return None
    if len(verifiers) == 1:
        return verifiers[0]
    return CompositeTokenVerifier(tuple(verifiers))


def options_from_environment() -> ContextureOptions:
    """Create safe serving options without a hidden anonymous/public default."""

    host = os.environ.get("OC_APP_MCP_HOST", "127.0.0.1")
    port = int(os.environ.get("OC_APP_MCP_PORT", "8940"))
    verifier = _configured_verifier()
    issuer = os.environ.get("OC_APP_AUTH_ISSUER", "").strip()
    resource = os.environ.get("OC_APP_AUTH_RESOURCE", "").strip()
    if verifier is not None:
        if not issuer or not resource:
            raise RuntimeError("authenticated OC App serving needs OC_APP_AUTH_ISSUER and OC_APP_AUTH_RESOURCE")
        auth = Auth(verifier=verifier, issuer=issuer, resource=resource)
    else:
        auth = None
    return ContextureOptions(
        transport="streamable-http", host=host, port=port,
        auth=auth, allowed_hosts=_csv("OC_APP_ALLOWED_HOSTS"),
        allowed_origins=_csv("OC_APP_ALLOWED_ORIGINS"),
        allow_anonymous=os.environ.get("OC_APP_ALLOW_ANONYMOUS") == "1",
    )


def main() -> None:
    """Serve the one compiled OC application through MCP and explicit REST."""

    options = options_from_environment()
    configure_logging(options.log_level)
    application = create_application(options)
    import uvicorn
    uvicorn.run(
        application,
        host=options.resolved_host,
        port=options.resolved_port,
        log_level="warning",
        access_log=False,
    )


if __name__ == "__main__":
    main()

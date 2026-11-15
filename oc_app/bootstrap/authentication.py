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


#: The whole surface a router connection may reach while it holds the seat.
ROUTER_SURFACE = ("automation",)
_AGENT_CREDENTIALS = frozenset({"hand", "oauth_mcp"})


class RouterCeilingVerifier(TokenVerifier):
    """Bind the connection a person named their router to the Automation Role.

    Every credential acts as its owner, so without a ceiling the person's
    resident Agent could reach everything the person can. The seat is a server
    record, never a token claim the client could choose: an OAuth client gets
    no special token, so the claim is added here, after verification.
    """

    def __init__(self, inner: TokenVerifier, is_router) -> None:
        self.inner = inner
        self.is_router = is_router

    async def verify(self, token: str):
        principal = await self.inner.verify(token)
        if principal is None or not principal.subject or not principal.client_id:
            return principal
        if str(principal.claims.get("credential_kind") or "") not in _AGENT_CREDENTIALS:
            return principal
        if not self.is_router(str(principal.subject), str(principal.client_id)):
            return principal
        return Principal(
            subject=principal.subject, client_id=principal.client_id, scopes=principal.scopes,
            claims={**principal.claims, "contexture_select": list(ROUTER_SURFACE)},
        )


def _router_seats(relational):
    """Read the seat table directly; Automation's use cases need a caller."""

    import sqlite3

    from ..modules.automation.adapters import SqlAutomationRepository
    repository = SqlAutomationRepository(factory=relational)

    def is_router(subject: str, client_id: str) -> bool:
        ref = subject if subject.startswith("principal://") else f"principal://{subject}"
        try:
            return repository.seat_for_client(ref, client_id) is not None
        except sqlite3.OperationalError:
            # A database older than the seat table has no router.
            return False
    return is_router


def configured_auth(*, issuer: str, resource: str, storage_catalog=None,
                    sql_runtime=None, project_api=None, account_store=None,
                    account_session_secret=None) -> Auth | None:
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
    relational = None
    if storage_catalog is not None or sql_runtime is not None:
        from .storage import configure_storage
        from ..modules.account.adapters.sql_store import AccountStore
        from ..modules.account.adapters.project_view import SqlAccountProjects
        from storage.relational import SqlStorageError
        _, runtime = configure_storage(catalog=storage_catalog, runtime=sql_runtime,
            path=sql_runtime.relational.path if sql_runtime is not None else None)
        relational = runtime.relational
        if account_store is not None:
            if (account_store.factory.path != runtime.relational.path
                    or tuple(m.identity() for m in account_store.factory.registry.migrations)
                    != tuple(m.identity() for m in runtime.relational.registry.migrations)):
                raise SqlStorageError('authentication Account store and SQL runtime disagree')
        else:
            if project_api is None:
                project_api = SqlAccountProjects(runtime.relational)
            account_store = AccountStore(factory=runtime.relational, project_api=project_api)
    if account_store is not None:
        project_api = account_store.projects(project_api)
    session_secret = (secret_from_environment() if account_session_secret is None
                      else account_session_secret)
    if session_secret:
        validate_secret(session_secret)
        if account_store is None:
            raise RuntimeError('session authentication requires an explicit Account SQL store')
        verifiers.append(AccountSessionTokenVerifier(session_secret, account_store, project_api=project_api))
    if credentials_configured(store=account_store):
        verifiers.append(AccountCredentialTokenVerifier(
            store=account_store, project_api=project_api,
            expected_resource=resource,
        ))
    if migration_verifier is not None:
        verifiers.append(migration_verifier)
    if not verifiers:
        return None
    if not issuer or not resource:
        raise RuntimeError(
            "authenticated OC App serving needs OC_APP_AUTH_ISSUER and OC_APP_AUTH_RESOURCE"
        )
    verifier = verifiers[0] if len(verifiers) == 1 else CompositeTokenVerifier(tuple(verifiers))
    if relational is not None:
        verifier = RouterCeilingVerifier(verifier, _router_seats(relational))
    return Auth(verifier=verifier, issuer=issuer, resource=resource)


__all__ = [
    "EnvironmentTokenVerifier", "ROUTER_SURFACE", "RouterCeilingVerifier", "configured_auth",
]

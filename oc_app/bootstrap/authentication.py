"""Compose deployment authentication without leaking Account adapters into Hosts."""

from __future__ import annotations

import importlib
import hmac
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


class AutomationTeamTokenVerifier(TokenVerifier):
    """Verify the installer-owned, read-only Automation Team workload token.

    The token is not a second Account or a user-facing credential.  It is a
    per-Instance workload secret shared only by OC App and the product-owned
    automation worker.  Its principal has no domain permissions and its
    Contexture selection is capped at the managed Team subtree.
    """

    async def verify(self, token: str):
        expected = os.environ.get("OC_AUTOMATION_TEAM_TOKEN", "")
        if not expected or not hmac.compare_digest(str(token), expected):
            return None
        return Principal(
            subject="automation://prefect",
            claims={
                "credential_kind": "internal_service",
                "service": "automation-team-read",
                "contexture_select": ["team"],
            },
        )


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
    if storage_catalog is not None or sql_runtime is not None:
        from .storage import configure_storage
        from ..modules.account.adapters.sql_store import AccountStore
        from ..modules.account.adapters.project_view import SqlAccountProjects
        from storage.relational import SqlStorageError
        _, runtime = configure_storage(catalog=storage_catalog, runtime=sql_runtime,
            path=sql_runtime.relational.path if sql_runtime is not None else None)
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
    return Auth(verifier=verifier, issuer=issuer, resource=resource)


__all__ = [
    "AutomationTeamTokenVerifier", "EnvironmentTokenVerifier", "configured_auth",
]

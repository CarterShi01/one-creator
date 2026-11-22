"""Account is the sole Hand/bootstrap credential and admission authority."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from oc_app.modules.account.adapters import credentials, users
from oc_app.modules.account.application.service import (
    AccountApplication, client_credential_label,
)
from oc_app.modules.project.adapters.declarations import catalog as project_declarations


def _check_last_seen_and_expiry(store) -> None:
    """06-F33 / 06-F36: verify records use (throttled) and expired rows are dropped."""
    import asyncio
    from datetime import datetime, timedelta, timezone

    assert users.ensure_owner("carol")["ok"]
    token = credentials.issue("carol-agent", owner="carol")["token"]
    verifier = credentials.AccountCredentialTokenVerifier(store=store.__class__(factory=store.factory))
    assert asyncio.run(verifier.verify(token)).subject == "carol"

    def seen() -> str | None:
        return next(row["last_seen"] for row in store.rows("oc_account_credential")
                    if row["label"] == "carol-agent" and not row["revoked"])

    first = seen()
    assert first, "a successful verification records last_seen"
    assert asyncio.run(verifier.verify(token)) is not None
    assert seen() == first, "last_seen is written at most every few minutes"
    old = (datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat().replace("+00:00", "Z")
    with store.factory.transaction() as connection:
        connection.execute("UPDATE oc_account_credential SET last_seen=? WHERE label='carol-agent'", (old,))
    assert asyncio.run(verifier.verify(token)) is not None
    assert seen() != old
    # An expired row is dropped by the next issuance; a revoked hand without
    # an expiry stays as a tombstone.
    expired = credentials.issue("carol-once", owner="carol", kind="bootstrap", ttl_seconds=60)
    with store.factory.transaction() as connection:
        connection.execute("UPDATE oc_account_credential SET expires_at='2000-01-01T00:00:00Z' "
                           "WHERE label='carol-once'")
    assert credentials.verify(expired["token"]) is None
    credentials.issue("carol-next", owner="carol")
    labels = {row["label"] for row in store.rows("oc_account_credential")}
    assert "carol-once" not in labels and "mac" in labels


def main() -> int:
    class DeclarationProjects:
        def list_projects(self) -> dict:
            rows = project_declarations.load_projects()
            return {"count": len(rows), "projects": rows}

    from oc_app.tests.account_sql_fixture import account_store, bind
    with tempfile.TemporaryDirectory() as temporary, bind(
        account_store(Path(temporary) / 'oc.db', project_api=DeclarationProjects())
    ) as store:
        assert users.ensure_owner("alice")["ok"]
        ledger = store.factory.path
        first = credentials.issue("mac", owner="alice")
        assert first["token"] not in json.dumps(store.rows('oc_account_credential'))
        assert credentials.verify(first["token"]).subject == "alice"
        architecture = credentials.issue(
            "architect", owner="alice", kind="architecture", engine="codex"
        )
        architecture_principal = credentials.verify(architecture["token"])
        assert architecture_principal
        assert architecture_principal.claims["credential_kind"] == "architecture"
        assert "oc:architecture" in architecture_principal.scopes
        assert "oc:mcp" not in architecture_principal.scopes
        second = credentials.issue("mac", owner="alice")
        assert credentials.verify(first["token"]) is None
        assert credentials.verify(second["token"])
        assert credentials.verify(architecture["token"])
        assert not credentials.revoke("mac", owner="nobody")
        assert credentials.revoke("mac", owner="alice")
        assert credentials.verify(second["token"]) is None
        bootstrap = credentials.issue("join-once", owner="alice", kind="bootstrap",
                                      ttl_seconds=60)
        principal = credentials.verify(bootstrap["token"])
        assert principal and principal.claims["credential_kind"] == "bootstrap"
        assert "permissions" not in principal.claims
        assert "oc:mcp" not in principal.scopes and "distribution:read" in principal.scopes
        client = credentials.issue("laptop-client", owner="alice", kind="client",
                                   engine="client")
        client_principal = credentials.verify(client["token"])
        assert client_principal and "client:manage" in client_principal.scopes
        assert "permissions" not in client_principal.claims
        assert "oc:mcp" not in client_principal.scopes
        generic_mcp = credentials.issue(
            "generic-mcp", owner="alice", kind="hand", engine="mcp"
        )
        generic_principal = credentials.verify(generic_mcp["token"])
        assert generic_principal and generic_principal.claims["engine"] == "mcp"
        assert "oc:mcp" in generic_principal.scopes
        # A device-authorized Machine belongs to its approver while the client
        # credential it was issued stays live.
        ownership = AccountApplication(
            accounts=None, project_api=None, actor=None, session_tokens=None,
            device_authorizations=None,
            credentials=SimpleNamespace(
                list_for_owner=credentials.list_for_owner
            ),
        )
        enrolled = credentials.issue(
            client_credential_label("machine://laptop-1"), owner="alice", kind="client",
            engine="client", machine_ref="machine://laptop-1",
        )
        assert ownership.machine_enrolled("alice", "machine://laptop-1")
        assert ownership.machine_enrolled("principal://alice", "machine://laptop-1")
        assert not ownership.machine_enrolled("bob", "machine://laptop-1")
        assert not ownership.machine_enrolled("alice", "machine://laptop-2")
        credentials.issue(client_credential_label("machine://old-box"), owner="alice",
                          kind="client", engine="client")
        assert ownership.machine_enrolled("alice", "machine://old-box"), "pre-record credential"
        assert credentials.revoke(enrolled["label"], owner="alice", kind="client")
        assert not ownership.machine_enrolled("alice", "machine://laptop-1")
        try:
            credentials.issue("hand-x", owner="alice", machine_ref="machine://laptop-1")
        except ValueError:
            pass
        else:
            raise AssertionError("a hand credential claimed a Machine")
        assert not hasattr(credentials, "reconcile_legacy")
        assert not hasattr(credentials, "register_digest")
        assert users.ensure_owner("bob")["ok"]
        invited = users.invite_identity("member-a", "member-a@example.test", role="member")
        assert invited["ok"]
        assert users.authenticate_identity(
            "https://api.workos.com", "member-a-subject", "member-a@example.test",
        )["ok"]
        member_architecture = credentials.issue(
            "member-architect", owner="member-a", kind="architecture",
            engine="cc",
        )
        member_principal = credentials.verify(member_architecture["token"])
        assert member_principal and "oc:architecture" in member_principal.scopes
        assert "permissions" not in member_principal.claims
        # Credential verification is AuthN-only. Capability revocation is
        # enforced live by Authorization at the application boundary.
        assert credentials.verify(member_architecture["token"])
        assert credentials.issue(
            "member-architect-2", owner="member-a", kind="architecture",
            engine="cc",
        )["ok"]
        assert users.set_status("alice", "suspended")["ok"]
        assert credentials.verify(architecture["token"]) is None
        assert credentials.verify(member_architecture["token"])
        _check_last_seen_and_expiry(store)
    print("Account credentials: issue, scope, revoke, last-use, expiry and suspension gates pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

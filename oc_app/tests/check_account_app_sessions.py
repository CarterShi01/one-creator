"""Desktop application sessions are per-device, revocable human credentials."""

from __future__ import annotations

import tempfile
from pathlib import Path

from oc_app.modules.account.adapters import credentials, users
from oc_app.modules.project.adapters.declarations import catalog as project_declarations


def main() -> int:
    class DeclarationProjects:
        def list_projects(self) -> dict:
            rows = project_declarations.load_projects()
            return {"count": len(rows), "projects": rows}

    from oc_app.tests.account_sql_fixture import account_store, bind
    with tempfile.TemporaryDirectory() as temporary, bind(
        account_store(Path(temporary) / "oc.db", project_api=DeclarationProjects())
    ) as store:
        assert users.ensure_owner("alice")["ok"]
        ledger = store.factory.path
        issued = credentials.issue("alice-laptop", owner="alice", engine="client",
                                   kind="app_session", selected=ledger)
        assert issued["token"].startswith("oc_app_session_")
        assert issued["expires_in"] == credentials.DEFAULT_APP_SESSION_TTL
        principal = credentials.verify(issued["token"], selected=ledger)
        assert principal is not None and principal.subject == "alice"
        assert principal.claims["credential_kind"] == "app_session"
        assert principal.claims["hand"] == "alice-laptop"
        # A human application session carries no machine or MCP scope.
        assert not ({"oc:mcp", "client:manage", "distribution:read"} & set(principal.scopes))
        # It is not machine admission.
        hashes = {row["h"] for row in credentials.public_admission(selected=ledger)["principals"]}
        assert credentials._hash(issued["token"]) not in hashes

        # Each device is independent; re-login on the same device replaces it.
        other = credentials.issue("alice-desktop", owner="alice", engine="client",
                                  kind="app_session", selected=ledger)
        replacement = credentials.issue("alice-laptop", owner="alice", engine="client",
                                        kind="app_session", selected=ledger)
        assert credentials.verify(issued["token"], selected=ledger) is None
        assert credentials.verify(replacement["token"], selected=ledger) is not None
        assert credentials.verify(other["token"], selected=ledger) is not None

        # Individually revocable.
        assert credentials.revoke("alice-desktop", owner="alice", kind="app_session", selected=ledger)
        assert credentials.verify(other["token"], selected=ledger) is None
        assert credentials.verify(replacement["token"], selected=ledger) is not None

        # Revoking all sessions (epoch bump) also ends application sessions.
        assert users.revoke_sessions("alice")["ok"]
        assert credentials.verify(replacement["token"], selected=ledger) is None

        # Bounded lifetime and a fixed client engine.
        for kwargs, error in (({"engine": "cc"}, "app_session_requires_client_engine"),
                              ({"engine": "client", "ttl_seconds": 10}, "invalid_app_session_ttl"),
                              ({"engine": "client", "ttl_seconds": credentials.MAX_APP_SESSION_TTL + 1},
                               "invalid_app_session_ttl")):
            try:
                credentials.issue("bad", owner="alice", kind="app_session", selected=ledger, **kwargs)
            except ValueError as raised:
                assert str(raised) == error, raised
            else:
                raise AssertionError(kwargs)

    print("Account app sessions: per-device issue, scope, admission exclusion, revocation and epoch gates pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

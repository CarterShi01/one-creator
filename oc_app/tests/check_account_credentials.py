"""Account is the sole Hand/bootstrap credential and admission authority."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from unittest.mock import patch

from oc_app.modules.account.adapters import credentials, users
from oc_app.modules.project.adapters.declarations import catalog as project_declarations


def main() -> int:
    class DeclarationProjects:
        def list_projects(self) -> dict:
            rows = project_declarations.load_projects()
            return {"count": len(rows), "projects": rows}

    from oc_app.tests.account_sql_fixture import account_store, bind
    with tempfile.TemporaryDirectory() as temporary, bind(
        account_store(Path(temporary) / 'oc.db', project_api=DeclarationProjects())
    ) as store:
        assert users.ensure_owner("alice", plain="correct horse battery staple")["ok"]
        ledger = store.factory.path
        first = credentials.issue("mac", owner="alice", selected=ledger)
        assert first["token"] not in json.dumps(store.rows('oc_account_credential'))
        assert credentials.verify(first["token"], selected=ledger).subject == "alice"
        architecture = credentials.issue(
            "architect", owner="alice", kind="architecture", engine="codex", selected=ledger
        )
        architecture_principal = credentials.verify(architecture["token"], selected=ledger)
        assert architecture_principal
        assert architecture_principal.claims["credential_kind"] == "architecture"
        assert "oc:architecture" in architecture_principal.scopes
        assert "oc:mcp" not in architecture_principal.scopes
        second = credentials.issue("mac", owner="alice", selected=ledger)
        assert credentials.verify(first["token"], selected=ledger) is None
        assert len(credentials.public_admission(selected=ledger)["principals"]) == 2
        assert not credentials.revoke("mac", owner="nobody", selected=ledger)
        assert credentials.revoke("mac", owner="alice", selected=ledger)
        assert credentials.verify(second["token"], selected=ledger) is None
        bootstrap = credentials.issue("join-once", owner="alice", kind="bootstrap",
                                      ttl_seconds=60, selected=ledger)
        principal = credentials.verify(bootstrap["token"], selected=ledger)
        assert principal and principal.claims["credential_kind"] == "bootstrap"
        assert principal.claims["permissions"] == ()
        assert "oc:mcp" not in principal.scopes and "distribution:read" in principal.scopes
        client = credentials.issue("laptop-client", owner="alice", kind="client",
                                   engine="client", selected=ledger)
        client_principal = credentials.verify(client["token"], selected=ledger)
        assert client_principal and "client:manage" in client_principal.scopes
        assert client_principal.claims["permissions"] == ("runtime.infrastructure",)
        assert "oc:mcp" not in client_principal.scopes
        generic_mcp = credentials.issue(
            "generic-mcp", owner="alice", kind="hand", engine="mcp", selected=ledger
        )
        generic_principal = credentials.verify(generic_mcp["token"], selected=ledger)
        assert generic_principal and generic_principal.claims["engine"] == "mcp"
        assert "oc:mcp" in generic_principal.scopes
        legacy = Path(temporary) / "legacy.json"
        legacy.write_text(json.dumps([{"label": "old", "hash": "a" * 64,
                                      "owner": "alice", "engine": "cc", "revoked": False}]))
        report = credentials.reconcile_legacy(legacy, selected=ledger)
        assert report["ok"] and not report["applied"] and report["live"] == [0]
        assert "a" * 64 not in json.dumps(report), "reconciliation leaked full digest"
        credentials.register_digest('a'*64,label='old',owner='alice',engine='cc')
        migrated = next(row for row in store.rows('oc_account_credential')
                        if row["hash"] == "a" * 64)
        assert migrated["projects"] == sorted(project_declarations.active_slugs())
        assert users.ensure_owner("bob", plain="correct horse battery staple")["ok"]
        invited = users.invite("member-a", role="member")
        assert users.activate(invited["code"], "member secure password")["ok"]
        member_architecture = credentials.issue(
            "member-architect", owner="member-a", kind="architecture",
            engine="cc", selected=ledger,
        )
        member_principal = credentials.verify(member_architecture["token"], selected=ledger)
        assert member_principal and "oc:architecture" in member_principal.scopes
        assert "architecture.use" in member_principal.claims["permissions"]
        changed = users.set_permissions(
            "member-a", "full-collaborator", {"architecture.use": False}, 1
        )
        assert changed["ok"] and changed["user"]["permission_revision"] == 2
        assert credentials.verify(member_architecture["token"], selected=ledger) is None
        try:
            credentials.issue(
                "member-architect-2", owner="member-a", kind="architecture",
                engine="cc", selected=ledger,
            )
        except PermissionError as error:
            assert "permission_required:architecture.use" in str(error)
        else:
            raise AssertionError("member without architecture.use issued a credential")
        assert users.set_status("alice", "suspended")["ok"]
        assert credentials.public_admission(selected=ledger)["principals"] == []
    print("Account credentials: issue, scope, revoke, reconcile and suspension gates pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

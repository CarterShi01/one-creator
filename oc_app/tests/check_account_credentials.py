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

    credentials.configure_project_api(DeclarationProjects())
    with tempfile.TemporaryDirectory() as temporary, patch.dict(
        os.environ, {"OC_PLATFORM_ROOT": temporary}, clear=False,
    ):
        assert users.ensure_owner("alice", plain="correct horse battery staple")["ok"]
        ledger = Path(temporary) / "credentials.json"
        first = credentials.issue("mac", owner="alice", selected=ledger)
        assert first["token"] not in ledger.read_text()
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
        assert "oc:mcp" not in principal.scopes and "distribution:read" in principal.scopes
        project = sorted(project_declarations.active_slugs())[0]
        runner = credentials.issue("worker", owner="alice", kind="runner", engine="runner",
                                   projects=[project], selected=ledger)
        runner_principal = credentials.verify(runner["token"], selected=ledger)
        assert runner_principal and runner_principal.claims["projects"] == (project,)
        assert runner_principal.claims["hand"] == "worker"
        assert {"runner:claim", "runner:write"} <= runner_principal.scopes
        activity = credentials.issue("laptop-activity", owner="alice", kind="activity",
                                     engine="activity", selected=ledger)
        activity_principal = credentials.verify(activity["token"], selected=ledger)
        assert activity_principal and activity_principal.claims["credential_kind"] == "activity"
        assert "activity:write" in activity_principal.scopes
        assert "oc:mcp" not in activity_principal.scopes
        assert "distribution:read" not in activity_principal.scopes
        assert "runner:claim" not in activity_principal.scopes
        client = credentials.issue("laptop-client", owner="alice", kind="client",
                                   engine="client", selected=ledger)
        client_principal = credentials.verify(client["token"], selected=ledger)
        assert client_principal and "client:manage" in client_principal.scopes
        assert "oc:mcp" not in client_principal.scopes
        try:
            credentials.issue("worker-", owner="alice", kind="runner", engine="runner",
                              projects=[project], selected=ledger)
        except ValueError as error:
            assert str(error) == "invalid_runner_id"
        else:
            raise AssertionError("invalid Activity node id was accepted as Runner label")
        assert credentials.revoke("worker", owner="alice", selected=ledger)
        assert credentials.verify(runner["token"], selected=ledger) is None
        legacy = Path(temporary) / "legacy.json"
        legacy.write_text(json.dumps([{"label": "old", "hash": "a" * 64,
                                      "owner": "alice", "engine": "cc", "revoked": False}]))
        report = credentials.reconcile_legacy(legacy, apply=True, selected=ledger)
        assert report["ok"] and report["applied"] and report["live"] == ["a" * 12]
        assert "a" * 64 not in json.dumps(report), "reconciliation leaked full digest"
        migrated = next(row for row in json.loads(ledger.read_text())["credentials"]
                        if row["hash"] == "a" * 64)
        assert migrated["projects"] == sorted(project_declarations.active_slugs())
        assert users.ensure_owner("bob", plain="correct horse battery staple")["ok"]
        invited = users.invite("member-a", role="member")
        assert users.activate(invited["code"], "member secure password")["ok"]
        try:
            credentials.issue(
                "member-architect", owner="member-a", kind="architecture",
                engine="cc", selected=ledger,
            )
        except PermissionError as error:
            assert "owner Account" in str(error)
        else:
            raise AssertionError("member Account issued an architecture credential")
        assert users.set_status("alice", "suspended")["ok"]
        assert credentials.public_admission(selected=ledger)["principals"] == []
    print("Account credentials: issue, scope, revoke, reconcile and suspension gates pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

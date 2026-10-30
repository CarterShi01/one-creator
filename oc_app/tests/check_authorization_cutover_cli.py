"""Authorization cutover requires a reviewed deterministic digest."""

from __future__ import annotations

from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile

from oc_app.bootstrap.owner_import import initialize_empty
from oc_app.bootstrap.storage import storage_runtime
from oc_app.hosts.cli.authorization_cutover import main
from oc_app.modules.account.adapters import users
from oc_app.modules.account.adapters.sql_store import AccountStore, bind
from oc_app.modules.project.adapters import ObjectDbProjectRepository
from oc_app.modules.project.domain import Project


def _call(*arguments: str) -> tuple[int, dict]:
    output = io.StringIO()
    with redirect_stdout(output):
        code = main(list(arguments))
    return code, json.loads(output.getvalue())


def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-authz-cutover-") as directory:
        database = Path(directory) / "object.db"
        runtime = storage_runtime(database)
        runtime.initialize()
        initialize_empty(dataset="account", factory=runtime.relational)
        store = AccountStore(factory=runtime.relational)
        with bind(store):
            users.ensure_owner("alice")
            assert users.invite_identity(
                "bob", "bob@example.test", "Bob", "member",
            )["ok"]
            assert users.authenticate_identity(
                "https://identity.example.test", "subject-bob", "bob@example.test", "Bob",
            )["ok"]
        ObjectDbProjectRepository(factory=runtime.relational).put(Project.model_validate({
            "slug": "apollo", "title": "Apollo", "tags": ["category:product"],
            "description": "Cutover fixture.", "owner_ref": "principal://alice",
            "revision": 1, "created_at": "2026-10-15T00:00:00Z",
            "updated_at": "2026-10-15T00:00:00Z",
        }), expected_revision=None)

        code, planned = _call(
            "plan", "--database", str(database), "--tenant-id", "acme",
        )
        assert code == 0 and planned["status"] == "planned"
        assert planned["account"]["counts"]["memberships"] == 2
        assert planned["project"]["counts"]["memberships"] == 2

        code, rejected = _call(
            "apply", "--database", str(database), "--tenant-id", "acme",
            "--approved-digest", "not-the-reviewed-plan",
        )
        assert code == 2 and rejected["status"] == "blocked"

        code, applied = _call(
            "apply", "--database", str(database), "--tenant-id", "acme",
            "--approved-digest", planned["approved_digest"],
        )
        assert code == 0 and applied["status"] == "active"
        assert applied["authority"]["counts"] == {
            "tenants": 1, "scopes": 4, "memberships": 4, "assignments": 2,
        }
        code, status = _call("status", "--database", str(database))
        assert code == 0 and status["status"] == "active"


def main_check() -> int:
    check()
    print("Authorization cutover CLI: deterministic plan, approval, apply, and status pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main_check())

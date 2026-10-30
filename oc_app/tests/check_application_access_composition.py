"""ApplicationServices resolves every enforced request from live AuthZ state."""

from __future__ import annotations

from pathlib import Path
import tempfile

from contexture import Principal
from contexture.core.principal import bound

from oc_app.bootstrap.services import ApplicationServices
from oc_app.modules.account.adapters import users
from oc_app.modules.authorization.adapters import LegacyAccountImporter, SqlAuthorizationRepository
from oc_app.tests.account_sql_fixture import account_store, bind


NOW = "2026-10-15T08:00:00+00:00"


def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-live-composition-") as directory:
        path = Path(directory) / "object.db"
        store = account_store(path)
        with bind(store):
            users.ensure_owner("alice")
            assert users.invite_identity("bob", "bob@example.test")["ok"]
            assert users.authenticate_identity(
                "https://identity.example.test", "subject-bob", "bob@example.test",
            )["ok"]
            accounts = users.list_users()["users"]
        repository = SqlAuthorizationRepository(factory=store.factory)
        importer = LegacyAccountImporter(repository)
        plan = importer.plan(tenant_id="acme", accounts=accounts, now=NOW)
        importer.apply(plan, approved_digest=plan.source_digest, activated_at=NOW)

        services = ApplicationServices(
            goal_db_path=path,
            storage_root=directory,
            tenant_id="acme",
            authorization_enforced=True,
        )
        with bound(Principal(
            subject="bob",
            scopes=frozenset({"oc:founder"}),
            claims={
                "founder": True,
                "projects": ["forged-project"],
                "permissions": ["account.manage"],
                "account_epoch": 1,
            },
        )):
            caller = services.caller()
            assert caller.principal_id == "bob" and caller.tenant_id == "acme"
            assert not caller.founder and "account.manage" not in caller.permissions
            assert caller.allowed_projects == ()
        with bound(Principal(subject="alice", claims={"account_epoch": 1})):
            caller = services.caller()
            assert caller.founder and "account.manage" in caller.permissions

        cold_root = Path(directory) / "cold-root"
        cold_path = cold_root / "object.db"
        cold_store = account_store(cold_path)
        with bind(cold_store):
            users.ensure_owner("alice")
        unavailable = ApplicationServices(
            goal_db_path=cold_path,
            storage_root=cold_root,
            tenant_id="acme",
            authorization_enforced=True,
        )
        with bound(Principal(subject="alice", claims={"account_epoch": 1})):
            try:
                unavailable.caller()
            except RuntimeError as error:
                assert "authorization_authority_inactive" in str(error)
            else:
                raise AssertionError("unavailable Authorization fell back to token authority")


def main() -> int:
    check()
    print("OC application access composition: live authority wins and unavailable AuthZ fails closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""The Account authority is identity-only while invitation remains intact."""

from __future__ import annotations

import tempfile
from pathlib import Path

from oc_app.bootstrap.owner_import import initialize_empty
from oc_app.bootstrap.storage import registered_schemas, storage_runtime
from oc_app.modules.account.adapters import users
from oc_app.modules.account.adapters.sql_store import AccountStore
from oc_app.tests.account_sql_fixture import account_store, bind
from storage.api import StorageRuntime


RETIRED_OPERATIONS = (
    "activate",
    "authenticate",
    "issue_owner_bootstrap",
    "owner_bootstrap_status",
    "activate_owner_bootstrap",
    "request_password_reset",
    "pending_password_resets",
    "issue_password_reset",
    "reset_password",
)


def check() -> None:
    assert all(not hasattr(users, name) for name in RETIRED_OPERATIONS)
    with tempfile.TemporaryDirectory(prefix="oc-account-identity-only-") as directory:
        store = account_store(Path(directory) / "object.db")
        with bind(store):
            owner = users.bootstrap_identity_owner(
                "owner-a", "owner@example.test", "Owner A",
            )
            assert owner["ok"] and owner["user"]["role"] == "owner"
            invited = users.invite_identity(
                "member-a", "member@example.test", "Member A",
            )
            assert invited["ok"] and invited["user"]["status"] == "invited"
            admitted = users.authenticate_identity(
                "https://api.workos.com", "workos-member-a",
                "member@example.test", "Member A",
            )
            assert admitted["ok"] and admitted["account"]["status"] == "active"

        with store.factory.read() as connection:
            tables = {
                row[0] for row in connection.execute(
                    "SELECT name FROM sqlite_schema WHERE type='table'"
                )
            }
            assert not tables.intersection({
                "oc_account_invite",
                "oc_account_password_reset_request",
                "oc_account_password_reset_grant",
                "oc_account_bootstrap_grant",
            })
            columns = {
                row[1] for row in connection.execute("PRAGMA table_info(oc_account_user)")
            }
            assert not any(column.startswith("password_") for column in columns)


def check_upgrade_revokes_pre_cutover_sessions() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-account-v4-upgrade-") as directory:
        path = Path(directory) / "object.db"
        schemas = registered_schemas()
        account_v4 = next(
            index for index, schema in enumerate(schemas)
            if schema.migration_id == "account.v4"
        )
        # New owners may append migrations after Account. Reconstruct the
        # pre-account.v4 prefix explicitly instead of assuming v4 stays last.
        legacy = StorageRuntime(path=path, migrations=schemas[:account_v4])
        legacy.initialize()
        initialize_empty(dataset="account", factory=legacy.relational)
        with bind(AccountStore(factory=legacy.relational)):
            assert users.ensure_owner("owner-a")["user"]["session_epoch"] == 1

        storage_runtime(path).upgrade()
        with storage_runtime(path).relational.read() as connection:
            epoch = connection.execute(
                "SELECT session_epoch FROM oc_account_user WHERE id='owner-a'"
            ).fetchone()[0]
            assert epoch == 2
            applied = connection.execute(
                "SELECT result FROM oc_storage_migration WHERE migration_id='account.v4'"
            ).fetchone()[0]
            assert applied == "applied"


def main() -> int:
    check()
    check_upgrade_revokes_pre_cutover_sessions()
    print("oc_app Account: identity-only authentication and email invitation pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

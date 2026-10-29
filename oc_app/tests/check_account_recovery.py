"""Account recovery and first-Owner grants are single-use, hash-only authorities."""

from __future__ import annotations

import tempfile
from pathlib import Path

from oc_app.modules.account.adapters import users
from oc_app.tests.account_sql_fixture import account_store, bind


PASSWORD = "correct horse battery staple"
NEW_PASSWORD = "new correct horse battery staple"


def check() -> None:
    assert users._bootstrap_link(
        "https://octopus.example/app/", "oc_bootstrap_fixture",
    ) == "https://octopus.example/app#bootstrap=oc_bootstrap_fixture"
    with tempfile.TemporaryDirectory(prefix="oc-account-recovery-") as directory:
        store = account_store(Path(directory) / "object.db")
        with bind(store):
            bootstrap = users.issue_owner_bootstrap(15)
            assert bootstrap["ok"] and bootstrap["code"].startswith("oc_bootstrap_")
            assert users.owner_bootstrap_status(bootstrap["code"])["state"] == "available"
            created = users.activate_owner_bootstrap(
                bootstrap["code"], "owner-a", "Owner A", PASSWORD,
            )
            assert created["ok"] and created["user"]["role"] == "owner"
            assert users.owner_bootstrap_status(bootstrap["code"])["state"] == "closed"
            assert users.issue_owner_bootstrap()["error"] == "bootstrap_closed"

            invited = users.invite("member-a")
            assert users.activate(invited["code"], PASSWORD)["ok"]
            unknown = users.request_password_reset("missing-user")
            known = users.request_password_reset("member-a")
            assert unknown == known == {"ok": True, "accepted": True}
            pending = users.pending_password_resets()["requests"]
            assert [row["user_id"] for row in pending] == ["member-a"]

            first = users.issue_password_reset("member-a", issued_by="owner-a")
            second = users.issue_password_reset("member-a", issued_by="owner-a")
            assert first["ok"] and second["ok"] and first["code"] != second["code"]
            assert users.reset_password(first["code"], NEW_PASSWORD)["error"] == "invalid_reset"
            before_epoch = users.session_epoch("member-a")
            changed = users.reset_password(second["code"], NEW_PASSWORD)
            assert changed["ok"] and changed["user"]["session_epoch"] == before_epoch + 1
            assert users.authenticate("member-a", PASSWORD) is None
            assert users.authenticate("member-a", NEW_PASSWORD)["id"] == "member-a"
            assert users.reset_password(second["code"], NEW_PASSWORD)["error"] == "invalid_reset"
            assert users.pending_password_resets()["requests"] == []

        with store.factory.read() as connection:
            payload = "\n".join(
                str(tuple(row)) for table in (
                    "oc_account_bootstrap_grant",
                    "oc_account_password_reset_grant",
                ) for row in connection.execute(f"SELECT * FROM {table}")
            )
            assert bootstrap["code"] not in payload
            assert first["code"] not in payload and second["code"] not in payload


def main() -> int:
    check()
    print("oc_app Account recovery: bootstrap/reset hash-only lifecycle passes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

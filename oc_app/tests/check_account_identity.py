"""External identities bind to local Accounts only through owner claims."""

from __future__ import annotations

import hashlib
import hmac
import os
import tempfile
from pathlib import Path
from unittest.mock import patch

from oc_app.http_api.identity_assertion import (
    IdentityAssertionVerifier,
    canonical_identity_assertion,
)
from oc_app.bootstrap.storage import activate_sql_storage, configure_storage
from oc_app.bootstrap.owner_import import initialize_empty
from oc_app.modules.account.adapters.sql_store import AccountStore, bind as bind_store
from oc_app.modules.account.adapters import users
from oc_app.tests.account_sql_fixture import account_store, bind


def _assertion(secret: str, *, nonce: str = "n" * 32) -> dict:
    value = {
        "issuer": "https://api.workos.com",
        "subject": "user_01M66TESTSUBJECT",
        "email": "Owner@Example.com",
        "display_name": "Owner Example",
        "issued_at": 1_000,
        "nonce": nonce,
    }
    value["signature"] = hmac.new(
        secret.encode(), canonical_identity_assertion(value), hashlib.sha256,
    ).hexdigest()
    return value


def check() -> None:
    secret = "identity-assertion-test-secret-at-least-32-bytes"
    verifier = IdentityAssertionVerifier(
        secret=secret, issuer="https://api.workos.com/", clock=lambda: 1_001,
    )
    verified = verifier.verify(_assertion(secret))
    assert verified == {
        "issuer": "https://api.workos.com",
        "subject": "user_01M66TESTSUBJECT",
        "email": "owner@example.com",
        "display_name": "Owner Example",
    }
    try:
        verifier.verify(_assertion(secret))
    except ValueError as error:
        assert str(error) == "identity_assertion_replayed"
    else:
        raise AssertionError("replayed assertion was accepted")
    bad = _assertion(secret, nonce="x" * 32)
    bad["email"] = "attacker@example.com"
    try:
        verifier.verify(bad)
    except ValueError as error:
        assert str(error) == "invalid_identity_assertion"
    else:
        raise AssertionError("tampered assertion was accepted")

    with tempfile.TemporaryDirectory(prefix="oc-account-identity-") as directory:
        store = account_store(Path(directory) / "object.db")
        with bind(store):
            users.ensure_owner("owner-a")
            unlinked = users.authenticate_identity(
                "https://api.workos.com/", "user_01M66TESTSUBJECT",
                "owner@example.com", "Owner Example",
            )
            assert unlinked == {"ok": False, "error": "identity_not_linked"}
            claim = users.authorize_identity("owner-a", "Owner@Example.com")
            assert claim["ok"] and claim["email"] == "owner@example.com"
            admitted = users.authenticate_identity(
                "https://api.workos.com/", "user_01M66TESTSUBJECT",
                "owner@example.com", "Owner Example",
            )
            assert admitted["ok"] and admitted["account"]["id"] == "owner-a"
            assert users.list_identities("owner-a") == [{
                "issuer": "https://api.workos.com",
                "subject": "user_01M66TESTSUBJECT",
                "email": "owner@example.com",
                "display_name": "Owner Example",
                "linked_at": admitted["account"]["last_login_at"],
                "last_login_at": admitted["account"]["last_login_at"],
            }]
            changed_email = users.authenticate_identity(
                "https://api.workos.com", "user_01M66TESTSUBJECT",
                "renamed@example.com", "Renamed Owner",
            )
            assert changed_email["ok"]
            assert users.list_identities("owner-a")[0]["email"] == "renamed@example.com"
            invited = users.invite_identity(
                "member-a", "member@example.com", "Member Example",
            )
            assert invited["user"]["status"] == "invited"
            activated = users.authenticate_identity(
                "https://api.workos.com", "user_01M66MEMBERSUBJECT",
                "member@example.com", "Member Example",
            )
            assert activated["account"]["status"] == "active"
            users.set_status("member-a", "suspended")
            suspended = users.authenticate_identity(
                "https://api.workos.com", "user_01M66MEMBERSUBJECT",
                "member@example.com", "Member Example",
            )
            assert suspended == {"ok": False, "error": "identity_not_active"}

    with tempfile.TemporaryDirectory(prefix="oc-account-identity-bootstrap-") as directory:
        store = account_store(Path(directory) / "object.db")
        with bind(store):
            created = users.bootstrap_identity_owner(
                "owner-b", "owner-b@example.com", "Owner B",
            )
            assert created["ok"] and "password" not in created["user"]
            repeated = users.bootstrap_identity_owner(
                "owner-b", "owner-b@example.com", "Owner B",
            )
            assert repeated["ok"] and repeated["user"]["id"] == "owner-b"
            admitted = users.authenticate_identity(
                "https://api.workos.com", "user_01M66OWNERBSUBJECT",
                "owner-b@example.com", "Owner B",
            )
            assert admitted["ok"] and admitted["account"]["role"] == "owner"
            linked_repeat = users.bootstrap_identity_owner(
                "owner-b", "owner-b@example.com", "Owner B",
            )
            assert linked_repeat["ok"] and linked_repeat["expires_at"] is None
            assert "password" not in admitted["account"]
            assert users.bootstrap_identity_owner(
                "owner-c", "owner-c@example.com",
            )["error"] == "bootstrap_closed"

    # The production CLI must resolve activation at the instance root, not at
    # the database's ``state/`` parent. This is the same layout used by the
    # container deployment and prevents an operator-only identity command from
    # failing after a valid storage cutover.
    with tempfile.TemporaryDirectory(prefix="oc-account-identity-cli-") as directory:
        root = Path(directory)
        catalog, runtime = configure_storage(storage_root=root)
        runtime.initialize()
        activate_sql_storage(
            catalog=catalog,
            runtime=runtime,
            mode="fresh",
            source_digest="account-identity-cli-fixture",
        )
        initialize_empty(dataset="account", factory=runtime.relational)
        with bind_store(AccountStore(factory=runtime.relational)):
            users.ensure_owner("owner-cli")
        with patch.dict(os.environ, {"OC_STORAGE_ROOT": str(root)}):
            assert users._main([
                "--database", str(runtime.relational.path),
                "identity-authorize", "owner-cli",
                "--email", "owner-cli@example.com",
            ]) == 0
        with runtime.relational.read() as connection:
            row = connection.execute(
                "SELECT user_id FROM oc_account_identity_claim WHERE email = ?",
                ("owner-cli@example.com",),
            ).fetchone()
        assert row is not None and row[0] == "owner-cli"


def main() -> int:
    check()
    print("oc_app Account identity: signed ingress and local mapping pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

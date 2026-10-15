"""Account device grants are hash-only, short-lived and one-shot."""

from __future__ import annotations

import base64
import hashlib
import json
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from oc_app.modules.account.adapters import device_authorizations as grants
from oc_app.modules.account.adapters import users
from oc_app.tests.account_sql_fixture import account_store, bind


VERIFIER = "a" * 43
CHALLENGE = base64.urlsafe_b64encode(
    hashlib.sha256(VERIFIER.encode()).digest()
).rstrip(b"=").decode()


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-device-grants-") as directory, bind(
        account_store(Path(directory) / 'oc.db')
    ) as store:
        ledger = store.factory.path
        users.ensure_owner('owner-a', plain='correct horse battery staple')
        now = datetime(2026, 9, 5, tzinfo=timezone.utc)
        created = grants.start(
            agent="pi",
            machine_ref="machine://singapore-2-a1b2c3d4",
            machine_label="Singapore 2",
            code_challenge=CHALLENGE,
            project_hint="algorithm_practice",
            selected=ledger,
            now=now,
        )
        assert created["state"] == "pending"
        assert grants.get(created["user_code"], selected=ledger, now=now)["agent"] == "pi"
        assert VERIFIER not in json.dumps(store.rows('oc_account_device'))
        assert "project_hint" not in grants.get(
            created["user_code"], selected=ledger, now=now,
        )

        approved = grants.approve(
            created["user_code"], owner="owner-a", selected=ledger, now=now,
        )
        assert approved["state"] == "approved"
        authorization_code = approved["authorization_code"]
        assert authorization_code not in json.dumps(store.rows('oc_account_device'))
        assert grants.exchange(
            authorization_code, "b" * 43, lambda _: {"ok": True},
            selected=ledger, now=now,
        )["error"] == "invalid_grant"
        issued = grants.exchange(
            authorization_code, VERIFIER,
            lambda row: {"ok": True, "owner": row["approved_by"]},
            selected=ledger,
            now=now,
        )
        assert issued == {"ok": True, "owner": "owner-a"}
        assert grants.exchange(
            authorization_code, VERIFIER, lambda _: {"ok": True},
            selected=ledger, now=now,
        )["error"] == "invalid_grant"
        assert grants.get(created["user_code"], selected=ledger, now=now)["error"] == "not_found"

        expiring = grants.start(
            agent="codex",
            machine_ref="machine://laptop-b2c3d4e5",
            machine_label="Laptop",
            code_challenge=CHALLENGE,
            selected=ledger,
            now=now,
        )
        expired = now + timedelta(seconds=grants.TTL_SECONDS + 1)
        assert grants.get(expiring["user_code"], selected=ledger, now=expired)["error"] == "not_found"
        generic = grants.start(
            agent="mcp",
            machine_ref="machine://generic-mcp-c3d4e5f6",
            machine_label="Generic MCP host",
            code_challenge=CHALLENGE,
            selected=ledger,
            now=now,
        )
        assert generic["agent"] == "mcp"
        assert store.rows('oc_account_device')

    print("Account device authorization: hash-only, approval and one-shot exchange pass")


if __name__ == "__main__":
    main()

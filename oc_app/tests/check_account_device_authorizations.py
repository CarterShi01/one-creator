"""Account device grants are hash-only, short-lived and one-shot."""

from __future__ import annotations

import json
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from oc_app.modules.account.adapters import device_authorizations as grants


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-device-grants-") as directory:
        ledger = Path(directory) / "grants.json"
        now = datetime(2026, 9, 5, tzinfo=timezone.utc)
        created = grants.start(
            agent="pi",
            machine_ref="machine://singapore-2-a1b2c3d4",
            machine_label="Singapore 2",
            project_hint="algorithm_practice",
            selected=ledger,
            now=now,
        )
        assert created["state"] == "pending"
        assert grants.get(created["user_code"], selected=ledger, now=now)["agent"] == "pi"
        assert created["device_code"] not in ledger.read_text(encoding="utf-8")
        assert grants.exchange(
            created["device_code"], lambda _: {"ok": True}, selected=ledger, now=now,
        )["error"] == "authorization_pending"

        approved = grants.approve(
            created["user_code"], owner="founder", selected=ledger, now=now,
        )
        assert approved["state"] == "approved"
        issued = grants.exchange(
            created["device_code"],
            lambda row: {"ok": True, "owner": row["approved_by"]},
            selected=ledger,
            now=now,
        )
        assert issued == {"ok": True, "owner": "founder"}
        assert grants.exchange(
            created["device_code"], lambda _: {"ok": True}, selected=ledger, now=now,
        )["error"] == "expired_token"
        assert grants.get(created["user_code"], selected=ledger, now=now)["error"] == "not_found"

        expiring = grants.start(
            agent="codex",
            machine_ref="machine://laptop-b2c3d4e5",
            machine_label="Laptop",
            selected=ledger,
            now=now,
        )
        expired = now + timedelta(seconds=grants.TTL_SECONDS + 1)
        assert grants.get(expiring["user_code"], selected=ledger, now=expired)["error"] == "not_found"
        document = json.loads(ledger.read_text(encoding="utf-8"))
        assert document["schema"] == grants.SCHEMA

    print("Account device authorization: hash-only, approval and one-shot exchange pass")


if __name__ == "__main__":
    main()

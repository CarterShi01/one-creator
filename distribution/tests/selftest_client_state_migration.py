#!/usr/bin/env python3
"""Legacy Client state moves once, privately, and leaves a stable receipt."""

from __future__ import annotations

import json
import stat
import tempfile
from pathlib import Path

from distribution.client.state import ClientLayout
from distribution.client.state.migrate import migrate, migrate_distribution_v3


def mode(path: Path) -> int:
    return stat.S_IMODE(path.stat().st_mode)


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="oc-client-state-") as directory:
        base = Path(directory)
        legacy = base / ".oc"
        activity = legacy / "activity"
        ledger = legacy / "installations" / "claude-code"
        activity.mkdir(parents=True)
        ledger.mkdir(parents=True)
        (activity / "config.json").write_text('{"old":true}\n', encoding="utf-8")
        (ledger / "user.json").write_text('{"release":"old"}\n', encoding="utf-8")
        activity.chmod(0o755)
        (activity / "config.json").chmod(0o644)
        target = ClientLayout.resolve(base / "client")

        receipt = migrate(target, legacy_root=legacy)
        activity_target = target.root / "components" / "activity"
        ledger_target = target.root / "installations" / "claude-code"
        assert not activity.exists() and not (legacy / "installations").exists()
        assert (activity_target / "config.json").read_text() == '{"old":true}\n'
        assert (ledger_target / "user.json").read_text() == '{"release":"old"}\n'
        assert mode(target.root) == 0o700 and mode(activity_target) == 0o700
        assert mode(activity_target / "config.json") == 0o600
        assert mode(ledger_target / "user.json") == 0o600
        receipt_path = target.migration_receipts / "client-layout-v1.json"
        before = (receipt_path.stat().st_mtime_ns, receipt_path.read_bytes())
        again = migrate(target, legacy_root=legacy)
        after = (receipt_path.stat().st_mtime_ns, receipt_path.read_bytes())
        assert again == receipt and after == before
        assert json.loads(before[1])["schema"] == "oc.client-state-migration/1"
        assert len(receipt["moved"]) == 2 and receipt["retained"] == []

        credentials = target.root / "credentials"
        credentials.mkdir(exist_ok=True)
        (credentials / "cc-token").write_text("legacy-hand\n")
        (credentials / "cc-token").chmod(0o600)
        (credentials / "access-token").write_text("legacy-catch-all\n")
        (credentials / "access-token").chmod(0o600)
        v3 = migrate_distribution_v3(target)
        canonical = credentials / "hands" / "claude-code"
        assert canonical.read_text() == "legacy-hand\n" and mode(canonical) == 0o600
        assert json.loads((target.root / "desired.json").read_text())["components"] == {
            "activity": "present", "runner": "present",
        }
        assert v3["retained"][0]["reason"] == "legacy-fallback-awaiting-online-repair"
        before_v3 = (target.migration_receipts / "distribution-v3.json").read_bytes()
        assert migrate_distribution_v3(target) == v3
        assert (target.migration_receipts / "distribution-v3.json").read_bytes() == before_v3

        unsafe_legacy = base / "unsafe" / ".oc"
        unsafe_activity = unsafe_legacy / "activity"
        unsafe_activity.mkdir(parents=True)
        (unsafe_activity / "outside").symlink_to(base / "outside")
        unsafe_target = ClientLayout.resolve(base / "unsafe-client")
        unsafe_receipt = migrate(unsafe_target, legacy_root=unsafe_legacy)
        assert unsafe_activity.exists(), "unsafe legacy state must not be moved"
        assert unsafe_receipt["retained"][0]["reason"] == "unsafe-symlink"

    print("OC Client state migration: private, idempotent, receipt-stable pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

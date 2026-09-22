"""Scheduled Message reconciliation for owner facts changed outside requests."""

from __future__ import annotations

from datetime import datetime, timezone

from oc_app.bootstrap.condition_reconciliation import reconcile_notebook_metadata


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def main(argv=None) -> int:
    print(reconcile_notebook_metadata(observed_at=_now()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

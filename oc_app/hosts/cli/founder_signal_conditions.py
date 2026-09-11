"""Narrow host entry points for deterministic FounderSignal conditions."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone

from oc_app.bootstrap.condition_reconciliation import reconcile_learning_observability


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("condition", choices=("learning",))
    state = parser.add_mutually_exclusive_group(required=True)
    state.add_argument("--stale", action="store_true")
    state.add_argument("--healthy", action="store_true")
    options = parser.parse_args(argv)
    from oc_app.bootstrap.storage import configure_storage
    catalog, runtime = configure_storage()
    runtime.check()
    result = reconcile_learning_observability(
        stale=options.stale, observed_at=_now(), storage_catalog=catalog, sql_runtime=runtime,
    )
    print(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

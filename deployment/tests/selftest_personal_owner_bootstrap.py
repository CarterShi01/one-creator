#!/usr/bin/env python3
"""Prove fresh Personal SQL owner activation is explicit and retry-safe."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from deployment.personal_owner_bootstrap import (
    PERSONAL_SQL_OWNERS,
    activate_personal_sql_owners,
)
from oc_app.bootstrap.storage import activate_sql_storage, configure_storage
from oc_app.modules.account.adapters.sql_store import AccountStore


def main() -> None:
    with tempfile.TemporaryDirectory() as raw:
        storage_root = Path(raw) / "storage"
        storage_root.mkdir(mode=0o700)
        catalog, runtime = configure_storage(storage_root=storage_root)
        runtime.initialize()
        activate_sql_storage(
            catalog=catalog,
            runtime=runtime,
            mode="fresh",
            source_digest="personal-owner-bootstrap-fixture",
        )
        with patch.dict(os.environ, {"OC_STORAGE_ROOT": str(storage_root)}):
            first = activate_personal_sql_owners()
            repeated = activate_personal_sql_owners()
        assert first["ok"] is True and repeated["ok"] is True
        owners = first["owners"]
        assert isinstance(owners, list)
        assert [row["dataset"] for row in owners] == list(PERSONAL_SQL_OWNERS)
        assert first["source_data_created"] is False
        with runtime.relational.read() as connection:
            for dataset in PERSONAL_SQL_OWNERS:
                state = connection.execute(
                    f"SELECT state FROM oc_{dataset}_authority WHERE id=1",
                ).fetchone()
                assert state is not None and state[0] == "active"
        with AccountStore(factory=runtime.relational).authentication_read():
            pass
    print("ContextOctopus Personal SQL owner bootstrap selftest: PASS")


if __name__ == "__main__":
    main()


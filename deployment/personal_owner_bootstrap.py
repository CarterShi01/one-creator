"""Explicitly activate the empty SQL owners required by a new Personal Instance."""

from __future__ import annotations

import json
import sys

from oc_app.bootstrap.owner_import import initialize_empty
from oc_app.bootstrap.storage import configure_storage

BOOTSTRAP_SCHEMA = "contextoctopus.personal-sql-owners/1"
PERSONAL_SQL_OWNERS = ("account", "schedule", "team", "usage")


class PersonalOwnerBootstrapError(RuntimeError):
    """A fresh Personal SQL authority could not be activated explicitly."""


def activate_personal_sql_owners() -> dict[str, object]:
    """Initialize the closed fresh-install owner set; repeat calls are safe."""
    _, runtime = configure_storage()
    runtime.check()
    activated = []
    for dataset in PERSONAL_SQL_OWNERS:
        plan = initialize_empty(dataset=dataset, factory=runtime.relational)
        activated.append({
            "dataset": dataset,
            "status": "active",
            "empty_initialization": plan.empty,
        })
    return {
        "schema": BOOTSTRAP_SCHEMA,
        "ok": True,
        "owners": activated,
        "source_data_created": False,
        "credentials_created": False,
    }


def main() -> int:
    try:
        result = activate_personal_sql_owners()
    except (OSError, RuntimeError, ValueError):
        result = {
            "schema": BOOTSTRAP_SCHEMA,
            "ok": False,
            "reason": "personal-sql-owner-activation-failed",
            "source_data_created": False,
            "credentials_created": False,
        }
    print(json.dumps(result, sort_keys=True))
    return 0 if result["ok"] else 2


if __name__ == "__main__":
    sys.exit(main())


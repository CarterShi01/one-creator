"""Seed only the prerequisites for an isolated Cockpit Next system journey.

This module is run by the local stack supervisor before any browser opens.  It
does not create the Task under test: that business action must come from the UI.
"""

from __future__ import annotations

import argparse
import os
from datetime import datetime, timezone
from pathlib import Path

from oc_app.modules.account.adapters import users
from oc_app.modules.project.adapters.objectdb_repository import ObjectDbProjectRepository
from oc_app.modules.project.domain.entities import Project


FIXTURE_USER = "e2e-owner"
FIXTURE_PASSWORD = "local-system-fixture-password"
FIXTURE_PROJECT = "system-e2e"


def seed(root: Path) -> None:
    resolved = root.resolve()
    os.environ["OC_PLATFORM_ROOT"] = os.fspath(resolved)
    os.environ["OC_STORAGE_ROOT"] = os.fspath(resolved)

    result = users.ensure_owner(
        FIXTURE_USER,
        display_name="System E2E Owner",
        plain=FIXTURE_PASSWORD,
    )
    if result.get("ok") is not True:
        raise RuntimeError("could not seed isolated owner")

    timestamp = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    ObjectDbProjectRepository().put(
        Project(
            slug=FIXTURE_PROJECT,
            title="系统端到端验证",
            category="verification",
            area="quality",
            description="仅存在于本次隔离运行中的 Cockpit Next 系统测试项目。",
            members=[FIXTURE_USER],
            owner_ref=f"principal://{FIXTURE_USER}",
            revision=1,
            created_at=timestamp,
            updated_at=timestamp,
        ),
        expected_revision=None,
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    args = parser.parse_args()
    seed(args.root)
    print("isolated system fixture ready")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

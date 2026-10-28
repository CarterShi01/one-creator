"""Functional smoke for an independently started ExpertCompose deployment."""

from __future__ import annotations

import os
from pathlib import Path

from oc_app.bootstrap.services import ApplicationServices
from oc_app.capabilities.team import declarations as team_declarations


def main() -> int:
    required = (
        "OC_STORAGE_ROOT",
        "OC_EXPERTCOMPOSE_URL",
        "OC_EXPERTCOMPOSE_RELEASE_ID",
        "OC_EXPERTCOMPOSE_SCOPE_REF",
    )
    missing = [name for name in required if not os.environ.get(name, "").strip()]
    if missing:
        raise RuntimeError("external smoke requires: " + ", ".join(missing))
    services = ApplicationServices(
        storage_root=Path(os.environ["OC_STORAGE_ROOT"]),
        principal="integration-owner",
        founder=True,
        authorization_enforced=False,
    )
    services.storage_runtime.initialize()
    roster = services.team_api.list_roster()
    minimum = int(os.environ.get("OC_EXPERTCOMPOSE_EXPECT_MIN_ROLES", "1"))
    assert roster["count"] >= minimum, roster
    expected = os.environ.get("OC_EXPERTCOMPOSE_EXPECT_PROFILE", "").strip()
    if expected:
        role = services.team_api.get_role(expected)
        assignment = services.team_api.resolve_assignment("one-creator", expected)
        assert assignment["profile"] == role
    if os.environ.get("OC_EXPERTCOMPOSE_COMPARE_LEGACY") == "1":
        released = sorted(roster["roles"], key=lambda row: row["name"])
        legacy = sorted(
            (profile.to_dict() for profile in team_declarations.profile_descriptors()),
            key=lambda row: row["name"],
        )
        assert released == legacy, {
            "released_only": sorted(
                {row["name"] for row in released} - {row["name"] for row in legacy}
            ),
            "legacy_only": sorted(
                {row["name"] for row in legacy} - {row["name"] for row in released}
            ),
        }
    print(
        "OC external ExpertCompose: "
        f"release={os.environ['OC_EXPERTCOMPOSE_RELEASE_ID']} roles={roster['count']} pass"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

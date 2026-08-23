"""Request identity must be task-local and never default to founder."""

from __future__ import annotations

import tempfile
from pathlib import Path

from contexture import Principal, bound

from oc_app.channels import OneCreatorChannels


def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-app-principal-") as directory:
        channels = OneCreatorChannels(storage_root=Path(directory))
        try:
            channels.caller()
        except PermissionError:
            pass
        else:
            raise AssertionError("missing request principal became an application caller")

        with bound(Principal(subject="member", claims={"projects": ["alpha"]})):
            assert channels.memory_principal == "member"
            assert channels.memory_allowed_projects == ("alpha",)
            assert not channels.memory_founder
            member_desk = channels.desk_repository
            assert member_desk.principal == "member"

        with bound(Principal(subject="founder", scopes=frozenset({"oc:founder"}),
                             claims={"projects": ["beta"]})):
            assert channels.memory_principal == "founder"
            assert channels.memory_founder
            founder_desk = channels.desk_repository
            assert founder_desk.principal == "founder"
            assert founder_desk.root != member_desk.root

        fixture = OneCreatorChannels(storage_root=Path(directory), principal="fixture",
                                     allowed_projects=("fixture-project",), founder=True)
        assert fixture.memory_principal == "fixture"
        assert fixture.memory_allowed_projects == ("fixture-project",)
        assert fixture.memory_founder


def main() -> int:
    check()
    print("oc_app request principal: per-request identity is fail-closed and test injection is explicit")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Request identity must be task-local and never default to founder."""

from __future__ import annotations

import tempfile
from pathlib import Path

from contexture import Principal
from contexture.core.principal import bound

from oc_app.bootstrap.services import OneCreatorChannels
from oc_app.tests.content_fixture import content_fixture


def check() -> None:
    with (tempfile.TemporaryDirectory(prefix="oc-app-principal-") as directory,
          content_fixture(directory) as content):
        from storage.api import StorageCatalog
        from oc_app.bootstrap.storage import storage_runtime
        catalog = StorageCatalog(storage_root=Path(directory))
        storage_runtime(catalog=catalog).initialize()
        channels = OneCreatorChannels(
            storage_root=Path(directory), content_store=content.store,
            content_owner="founder",
        )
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
            for operation in (
                lambda: channels.desk_api.write_desk("scope.txt", b"member"),
                lambda: channels.desk_api.read_desk("scope.txt"),
            ):
                try:
                    operation()
                except PermissionError as error:
                    assert "founder-only" in str(error)
                else:
                    raise AssertionError("a member accessed the private OC Desk")

        with bound(Principal(subject="founder", scopes=frozenset({"oc:founder"}),
                             claims={"projects": ["beta"]})):
            assert channels.memory_principal == "founder"
            assert channels.memory_founder
            channels.desk_api.write_desk("scope.txt", b"founder")
            assert channels.desk_api.read_desk("scope.txt")["data"] == b"founder"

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

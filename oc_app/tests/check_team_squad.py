"""Project Team runtime selection remains a single Storage-owned fact."""
from __future__ import annotations

import os
import tempfile

from types import SimpleNamespace

from oc_app.modules.team.adapters import JsonDraftRepository, YamlSquadRepository
from oc_app.modules.team.application import TeamActor, TeamApplication


def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-team-squad-") as directory:
        prior = os.environ.get("OC_STORAGE_ROOT")
        os.environ["OC_STORAGE_ROOT"] = directory
        try:
            application = TeamApplication(
                SimpleNamespace(), YamlSquadRepository(), JsonDraftRepository(),
                actor=lambda: TeamActor("member", allowed_projects=("demo",)),
                clock=lambda: "2026-08-25T00:00:00Z",
            )
            assert application.get_squad("demo") == {"project": "demo", "configured": False,
                                          "enabled": {"profiles": [], "skills": [], "mcp": [], "plugins": []}}
            first = application.set_squad("demo", "profile", ["builder", "builder"], None)
            assert first["enabled"]["profiles"] == ["builder"]
            second = application.set_squad("demo", "profile", ["reviewer"], ["builder"])
            assert second["enabled"]["profiles"] == ["reviewer"]
            assert application.get_squad("demo")["configured"] is True
        finally:
            if prior is None:
                os.environ.pop("OC_STORAGE_ROOT", None)
            else:
                os.environ["OC_STORAGE_ROOT"] = prior


if __name__ == "__main__":
    check()
    print("oc_app Team squad: Storage ownership and idempotent selection pass")

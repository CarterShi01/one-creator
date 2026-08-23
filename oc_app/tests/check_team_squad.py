"""Project Team runtime selection remains a single Storage-owned fact."""
from __future__ import annotations

import os
import tempfile

from oc_app.domains.team.infrastructure import squad


def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-team-squad-") as directory:
        prior = os.environ.get("OC_STORAGE_ROOT")
        os.environ["OC_STORAGE_ROOT"] = directory
        try:
            assert squad.get("demo") == {"project": "demo", "configured": False,
                                          "enabled": {"profiles": [], "skills": [], "mcp": [], "plugins": []}}
            first = squad.set("demo", "profile", ["builder", "builder"], None)
            assert first["enabled"]["profiles"] == ["builder"]
            second = squad.set("demo", "profile", ["reviewer"], ["builder"])
            assert second["enabled"]["profiles"] == ["reviewer"]
            assert squad.get("demo")["configured"] is True
        finally:
            if prior is None:
                os.environ.pop("OC_STORAGE_ROOT", None)
            else:
                os.environ["OC_STORAGE_ROOT"] = prior


if __name__ == "__main__":
    check()
    print("oc_app Team squad: Storage ownership and idempotent selection pass")

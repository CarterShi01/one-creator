"""Hermes Provider usage projection contains metadata only."""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

from hermes.provider_service import skill_usage


def check() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        home = Path(temporary)
        target = home / "profiles" / "dev" / "skills"
        target.mkdir(parents=True)
        (target / ".usage.json").write_text(json.dumps({
            "build": {"use_count": 3, "view_count": 2, "state": "active",
                      "pinned": True, "secret": "must-not-leak", "body": "private"}
        }), encoding="utf-8")
        rows = skill_usage(str(home))
        assert rows == {"dev": {"build": {
            "use_count": 3, "view_count": 2, "state": "active", "pinned": True,
        }}}
    print("Hermes Provider boundary: metadata-only skill usage passes")


if __name__ == "__main__":
    check()

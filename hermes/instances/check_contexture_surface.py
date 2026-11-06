"""Verify every Hermes profile declares its Contexture root boundary."""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path

import yaml

from hermes.instances.contexture_surface import validate_contexture_surface


SELECTIONS = {
    "team": "team",
    "cron": "team,work,project/resource/read",
    "information": "information,team,project,work,notebook",
}


def _declaration(instance: str) -> dict:
    path = Path(__file__).parent / instance / "config.example.yaml"
    profile = yaml.safe_load(path.read_text(encoding="utf-8"))
    return profile["mcp_servers"]["oc-app"]


def check() -> None:
    for instance, selection in SELECTIONS.items():
        declaration = _declaration(instance)
        validate_contexture_surface(
            declaration,
            selection=selection,
            instance=instance.title(),
        )

        invalid = deepcopy(declaration)
        invalid["headers"]["Contexture-Select"] = "project"
        try:
            validate_contexture_surface(
                invalid,
                selection=selection,
                instance=instance.title(),
            )
        except RuntimeError:
            pass
        else:
            raise AssertionError(f"{instance} accepted an unexpected root boundary")


if __name__ == "__main__":
    check()
    print("Hermes Contexture surface profiles: PASS")

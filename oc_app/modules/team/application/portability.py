"""Team resource packages keep native definitions, never executable code or credentials."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from oc_app.platform.resource_package import ResourcePackage, build_resource_package

from ..api import TeamAPI

LEGACY_REPRESENTATION = "contexture.directory/v1"
BUSINESS_REPRESENTATION = "oc.team-package/2"


class TeamPortability:
    def __init__(self, *, team: TeamAPI, directory: Callable[[], Any],
                 clock: Callable[[], str]):
        self.team = team
        self.directory = directory
        self.clock = clock

    def authorize(self, ref: str) -> None:
        self.team.get_role(ref.removeprefix("team/"))

    def _directory(self):
        value = self.directory()
        if value is None:
            raise RuntimeError("managed_team_directory_unavailable")
        return value

    def snapshot(self, name: str) -> ResourcePackage:
        profile = self.team.get_role(name)
        snapshot = self._directory().export_member(name, graph_version=profile.get("graph_version"))
        return build_resource_package(
            kind="team",
            source={"ref": f"team/{name}", "title": profile.get("title") or name,
                    "revision": str(snapshot["revision"])},
            files={f"team/{path}": data for path, data in snapshot["files"].items()},
            metadata={"profile": profile,
                      "representation": BUSINESS_REPRESENTATION if snapshot.get("business_roles") else LEGACY_REPRESENTATION,
                      **({"directory_format": LEGACY_REPRESENTATION} if snapshot.get("business_roles") else {})},
            dependencies=snapshot["dependencies"], created_at=self.clock(),
        )

    def starter(self, entry: dict) -> ResourcePackage:
        hand = entry.get("execution_hand")
        if hand is not None and (not isinstance(hand, str) or not hand):
            raise ValueError("expert_execution_hand_invalid")
        directory = self._directory().template_member(entry, hand)
        return build_resource_package(
            kind="team",
            source={"ref": f"team/{entry['id']}", "title": entry["name"],
                    "revision": entry["version"]},
            files={f"team/{path}": data for path, data in directory.items()},
            metadata={"profile": {
                "name": entry["id"], "title": entry["name"], "hand": hand or "",
                "description": entry["description"], "assignable": hand is not None,
                "compatible_harnesses": list(entry["harnesses"]),
            },
                      "representation": LEGACY_REPRESENTATION if hand else BUSINESS_REPRESENTATION,
                      **({} if hand else {"directory_format": LEGACY_REPRESENTATION}),
                      "license": "OC bundled"},
            created_at="2026-11-26T00:00:00Z",
        )

    @staticmethod
    def _files(package: ResourcePackage) -> dict[str, bytes]:
        metadata = package.manifest["metadata"]
        representation = metadata.get("representation")
        if (package.manifest["kind"] != "team"
                or not isinstance(representation, str)
                or representation not in {LEGACY_REPRESENTATION, BUSINESS_REPRESENTATION}
                or (representation == BUSINESS_REPRESENTATION
                    and metadata.get("directory_format") != LEGACY_REPRESENTATION)):
            raise ValueError("share_native_team_package_required")
        if any(not path.startswith("team/") for path in package.files):
            raise ValueError("share_team_file_outside_directory")
        return {path.removeprefix("team/"): data for path, data in package.files.items()}

    def preview(self, package: ResourcePackage, *, target_slug: str | None = None) -> dict:
        if target_slug is not None:
            raise ValueError("team_import_does_not_accept_a_project_slug")
        profile = package.manifest["metadata"].get("profile")
        if not isinstance(profile, dict) or not isinstance(profile.get("name"), str):
            raise ValueError("share_team_profile_invalid")
        conflicts: list[str] = []
        try:
            self.team.get_role(profile["name"])
        except KeyError:
            pass
        else:
            conflicts.append("team_member_already_exists_no_implicit_overwrite")
        value = self._directory().preview_member(
            self._files(package), profile["name"],
            allow_business_roles=package.manifest["metadata"]["representation"] == BUSINESS_REPRESENTATION,
        )
        conflicts.extend(str(item.get("reason") or "team_directory_refused")
                         for item in value.get("refused", ()))
        return {
            "kind": "team", "source_ref": package.manifest["source"]["ref"],
            "target_slug": None,
            "files": [{**row, "action": "add_team_definition"}
                      for row in package.manifest["files"]],
            "dependencies": [
                {"ref": row["ref"], "resolved": not value.get("refused")}
                for row in package.manifest["dependencies"]
            ],
            "conflicts": conflicts, "can_commit": not conflicts,
        }

    def commit(self, package: ResourcePackage, plan: dict) -> dict:
        fresh = self.preview(package)
        if not fresh["can_commit"]:
            raise RuntimeError("share_team_import_conflict")
        result = self._directory().commit_member(
            self._files(package), package.manifest["metadata"]["profile"]["name"],
            allow_business_roles=package.manifest["metadata"]["representation"] == BUSINESS_REPRESENTATION,
        )
        return {
            "kind": "team", "status": "imported", "revision": result.get("revision"),
            "message": "Team definitions accepted; external tool credentials remain with your Agent.",
        }


__all__ = ["BUSINESS_REPRESENTATION", "LEGACY_REPRESENTATION", "TeamPortability"]

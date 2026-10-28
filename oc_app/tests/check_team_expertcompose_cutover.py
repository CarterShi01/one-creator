"""OC can consume one published ExpertNet without importing ExpertCompose."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from unittest.mock import patch

from oc_app.bootstrap.services import ApplicationServices


def _published_release(root: Path) -> Path:
    artifact = root / "artifact"
    artifact.mkdir()
    blueprint = {
        "schema_version": 1,
        "blueprint_id": "bp_cutover",
        "roots": [{
            "name": "team",
            "description": "Published OC team.",
            "instructions": "Route work to the released experts.",
            "skills": [],
            "annotations": {},
            "children": [{
                "name": "engineering",
                "description": "Engineering experts.",
                "instructions": "Coordinate engineering work.",
                "skills": [],
                "annotations": {},
                "children": [{
                    "name": "release-reviewer",
                    "description": "Reviews releases.",
                    "instructions": "Inspect the release evidence before approval.",
                    "children": [],
                    "skills": [{
                        "name": "release-review",
                        "instructions": "Check the release contract and cite evidence.",
                    }],
                    "annotations": {
                        "oc.profile_name": "release-reviewer",
                        "oc.hand": "claude-code",
                        "oc.project": "one-creator",
                        "oc.division": "engineering/release",
                        "oc.model": "tc-code",
                        "oc.fallback_hands": ["hermes"],
                        "oc.connectors": [],
                        "oc.mcp_bindings": [],
                        "oc.plugins": [],
                        "oc.is_orchestrator": False,
                        "oc.compatible_harnesses": ["claude-code"],
                    },
                }],
            }],
        }],
    }
    (artifact / "expert-blueprint.json").write_text(
        json.dumps(blueprint, ensure_ascii=False), encoding="utf-8",
    )
    manifest = root / "release.json"
    manifest.write_text(json.dumps({
        "status": "published",
        "blueprint_id": "bp_cutover",
        "artifact_path": str(artifact),
    }), encoding="utf-8")
    return manifest


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="oc-expertcompose-cutover-") as directory:
        root = Path(directory)
        manifest = _published_release(root)
        with patch.dict(os.environ, {
            "OC_EXPERTCOMPOSE_RELEASE_MANIFEST": str(manifest),
            "OC_AUTHORIZATION_ENFORCED": "0",
        }):
            services = ApplicationServices(
                storage_root=root / "storage", principal="owner", founder=True,
            )
            services.storage_runtime.initialize()
            roster = services.team_api.list_roster()
            assert roster["count"] == 1
            assert roster["roles"][0]["name"] == "release-reviewer"
            assert services.team_api.scope_roster("division ~ engineering")["count"] == 1
            assignment = services.team_api.resolve_assignment(
                "one-creator", "release-reviewer",
            )
            assert assignment["profile"]["skills"] == ["release-review"]
            assert services.team_api.capability_material(
                "role", "release-reviewer",
            )["bytes"] > 0
            assert services.team_api.capability_material(
                "skill", "release-review",
            )["bytes"] > 0
    print("OC Team cutover: published ExpertNet drives roster and assignment pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

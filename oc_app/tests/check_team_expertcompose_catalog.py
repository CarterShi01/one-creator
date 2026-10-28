"""ExpertNet release projection satisfies OC's existing Team catalog port."""

from __future__ import annotations

from oc_app.modules.team.adapters import ExpertNetProfileCatalog


def main() -> int:
    blueprint = {
        "schema_version": 1,
        "roots": [{
            "name": "team", "children": [{
                "name": "engineering", "children": [{
                    "name": "architect",
                    "description": "Review boundaries.",
                    "instructions": "Inspect before changing the system.",
                    "children": [],
                    "skills": [{
                        "name": "architecture-review",
                        "instructions": "Review contracts and cite evidence.",
                    }],
                    "annotations": {
                        "oc.profile_name": "architect",
                        "oc.hand": "claude-code",
                        "oc.project": "*",
                        "oc.division": "engineering",
                        "oc.model": "tc-code",
                        "oc.fallback_hands": ["hermes"],
                        "oc.connectors": ["context7"],
                        "oc.mcp_bindings": [],
                        "oc.plugins": ["architecture"],
                        "oc.is_orchestrator": False,
                        "oc.compatible_harnesses": ["claude-code"],
                    },
                }], "skills": [], "annotations": {},
            }], "skills": [], "annotations": {},
        }],
    }
    catalog = ExpertNetProfileCatalog(blueprint=lambda: blueprint, hands=lambda: ())
    profiles = catalog.profiles()
    assert len(profiles) == 1
    profile = profiles[0]
    assert profile.name == "architect"
    assert profile.hand == "claude-code"
    assert profile.division == "engineering"
    assert profile.fallback_hands == ("hermes",)
    assert profile.skills == ("architecture-review",)
    assert catalog.profile_body("architect") == b"Inspect before changing the system."
    assert catalog.skill_body("architecture-review") == b"Review contracts and cite evidence."
    print("OC Team ExpertCompose adapter: immutable Profile projection pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

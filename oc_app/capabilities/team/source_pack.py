"""Export OC Team declarations as inert ExpertCompose source data."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from typing import Any

from . import bodies
from .declarations import profile_descriptors
from .profiles import ROSTER


def build_source_pack() -> dict[str, Any]:
    """Project declarations without exposing Role objects or executable code."""

    descriptors = profile_descriptors()
    skill_descriptions: dict[str, str] = {}
    skill_uses: dict[str, tuple[str, ...]] = {}
    for factory in ROSTER:
        profile = factory()
        for skill in profile.skills:
            skill_descriptions.setdefault(skill.name, skill.description)
            declared_uses = tuple(skill.uses)
            previous = skill_uses.setdefault(skill.name, declared_uses)
            if previous != declared_uses:
                raise ValueError(
                    f"Team Skill {skill.name!r} has conflicting uses declarations"
                )

    skills = [
        {
            "name": name,
            "description": skill_descriptions[name],
            "instructions": bodies.skill(name),
            "uses": list(skill_uses[name]),
        }
        for name in sorted(skill_descriptions)
    ]
    roles = []
    for profile in descriptors:
        role_name = _name(profile.name)
        roles.append({
            "name": role_name,
            "description": profile.description,
            "instructions": bodies.profile(profile.name),
            "path": _division_path(profile.division),
            "skills": list(profile.skills),
            "tools": list(profile.connectors),
            "annotations": {
                "oc.profile_name": profile.name,
                "oc.hand": profile.hand,
                "oc.project": profile.project,
                "oc.division": profile.division,
                "oc.model": profile.model,
                "oc.fallback_hands": list(profile.fallback_hands),
                "oc.connectors": list(profile.connectors),
                "oc.mcp_bindings": [item.to_dict() for item in profile.mcp_bindings],
                "oc.plugins": list(profile.plugins),
                "oc.is_orchestrator": profile.is_orchestrator,
                "oc.compatible_harnesses": list(profile.compatible_harnesses),
            },
        })
    value: dict[str, Any] = {
        "format": "expertcompose.source-pack.v2",
        "name": "one-creator-team",
        "title": "one-creator Expert Team",
        "objective": (
            "Preserve OC's reviewed expert responsibilities and procedures as an "
            "independently governed ExpertNet."
        ),
        "roles": roles,
        "skills": skills,
        "messages": [
            *(
                {"role": f"role:{item['name']}", "content": item["instructions"]}
                for item in roles
            ),
            *(
                {"role": f"skill:{item['name']}", "content": item["instructions"]}
                for item in skills
            ),
        ],
    }
    value["content_sha256"] = source_pack_digest(value)
    return value


def source_pack_digest(value: dict[str, Any]) -> str:
    semantic = dict(value)
    semantic.pop("content_sha256", None)
    raw = json.dumps(semantic, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()


def _name(value: str) -> str:
    words = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "-", value)
    normalized = re.sub(r"[^a-zA-Z0-9]+", "-", words).strip("-").lower()
    if not normalized:
        raise ValueError(f"Team declaration name {value!r} cannot be exported")
    return normalized


def _division_path(value: str) -> list[str]:
    division = str(value or "general").strip().replace("gtm-", "gtm/")
    if division.startswith("ops-"):
        division = "operations/" + division.removeprefix("ops-")
    return [_name(segment) for segment in division.split("/") if segment.strip()]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Export OC Team declarations as an inert ExpertCompose source pack."
    )
    parser.parse_args(argv)
    text = json.dumps(build_source_pack(), ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["build_source_pack", "main", "source_pack_digest"]

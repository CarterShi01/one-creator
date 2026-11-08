"""Typed projection of Contexture-native Profile and Hand declarations."""

from functools import cache

from oc_app.modules.team.api import (
    HandDescriptor,
    McpBindingDescriptor,
    ProfileDescriptor,
)

from . import bodies
from .hands import HANDS
from .profiles import ROSTER


@cache
def profile_descriptors() -> tuple[ProfileDescriptor, ...]:
    return tuple(profile_descriptor(factory()) for factory in ROSTER)


def profile_descriptor(profile) -> ProfileDescriptor:
    """Project an existing compiled/authored Profile without constructing another."""
    declared = type(profile)
    bindings = tuple(binding.to_dict() for binding in declared.mcp_bindings)
    return ProfileDescriptor(
            name=profile.name,
            hand=declared.hand.name,
            project=declared.project,
            division=declared.division,
            model=declared.model,
            description=profile.description,
            fallback_hands=tuple(hand.name for hand in declared.fallback_hands),
            skills=tuple(sorted(skill.name for skill in profile.skills)),
            connectors=tuple(sorted(declared.connectors)),
            mcp_bindings=tuple(McpBindingDescriptor(
                binding_id=item["binding_id"], target=item["target"],
                route=item["route"], role_ref=item["role_ref"],
                contract_digest=item["contract_digest"], tool_count=item["tool_count"],
                exposure=item["exposure"], required=item["required"],
            ) for item in bindings),
            plugins=tuple(sorted(declared.plugins)),
            is_orchestrator=any(skill.name == "kanban-orchestrator" for skill in profile.skills),
            compatible_harnesses=tuple(sorted(declared.hand.harnesses)),
        )


@cache
def hand_descriptors() -> tuple[HandDescriptor, ...]:
    return tuple(HandDescriptor(hand.name, hand.display, hand.when_to_use,
                                tuple(sorted(hand.supports)),
                                tuple(sorted(hand.harnesses))) for hand in HANDS)


def profile_body(name: str) -> bytes | None:
    try: return bodies.profile(name).encode("utf-8")
    except FileNotFoundError: return None


def skill_body(name: str) -> bytes | None:
    try: return bodies.skill(name).encode("utf-8")
    except FileNotFoundError: return None


__all__ = [
    "ROSTER", "hand_descriptors", "profile_body", "profile_descriptor", "profile_descriptors",
    "skill_body",
]

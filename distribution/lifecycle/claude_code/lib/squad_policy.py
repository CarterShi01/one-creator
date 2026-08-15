#!/usr/bin/env python3
"""Hand-neutral policy kernel behind Distribution's squad runtime gate."""
from __future__ import annotations

KIND_TO_KEY = {
    "profile": "profiles", "skill": "skills", "mcp": "mcp",
    "cc-plugin": "plugins",
}
GATEABLE_KINDS = ("profile", "skill", "mcp")
DENY_WHEN_KIND_EMPTY = {"profile": True, "mcp": True, "skill": False}
ALLOW = "allow"
DENY = "deny"


class ResourceRef:
    """Target-neutral identity of a resource mentioned by a Hand event."""

    __slots__ = ("kind", "name")

    def __init__(self, kind: str, name: str):
        self.kind = kind
        self.name = name or ""

    def __repr__(self):
        return f"ResourceRef({self.kind!r}, {self.name!r})"

    def __eq__(self, other):
        return (isinstance(other, ResourceRef)
                and (self.kind, self.name) == (other.kind, other.name))


class Verdict:
    __slots__ = ("decision", "reason")

    def __init__(self, decision: str, reason: str = ""):
        self.decision = decision
        self.reason = reason

    @property
    def allowed(self) -> bool:
        return self.decision == ALLOW

    def __repr__(self):
        return f"Verdict({self.decision!r}, {self.reason!r})"


def enabled_names(squad_enabled, kind) -> set:
    return set((squad_enabled or {}).get(KIND_TO_KEY.get(kind, kind)) or [])


def decide(ref, squad_enabled, managed) -> Verdict:
    """Allow non-OC resources and gate only OC-managed, gateable resources."""
    if ref is None or not ref.name or ref.kind not in GATEABLE_KINDS:
        return Verdict(ALLOW, "non-gateable")
    managed_set = set((managed or {}).get(ref.kind) or [])
    if ref.name not in managed_set:
        return Verdict(ALLOW, f"{ref.kind} '{ref.name}' 非 OC 管辖 → 放行")
    enabled = enabled_names(squad_enabled, ref.kind)
    if ref.name in enabled:
        return Verdict(ALLOW, f"{ref.kind} '{ref.name}' 已在本项目 squad → 放行")
    if not enabled and not DENY_WHEN_KIND_EMPTY.get(ref.kind, True):
        return Verdict(ALLOW, f"{ref.kind} 本项目未采纳 → 放行")
    return Verdict(
        DENY,
        f"{ref.kind} '{ref.name}' 不在本项目 squad。先加入本项目 squad 再继续。",
    )


__all__ = ["ALLOW", "DENY", "GATEABLE_KINDS", "KIND_TO_KEY", "ResourceRef",
           "Verdict", "decide", "enabled_names"]

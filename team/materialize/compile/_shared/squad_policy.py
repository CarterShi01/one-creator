#!/usr/bin/env python3
"""The hand-neutral policy kernel behind the squad runtime gate.

One of the system's most central pieces of value: the policy of whether a
resource should be allowed is stripped entirely out of any specific hand. This
module is pure — zero I/O, zero platform dependency — and each hand's gate
adapter only has three jobs: translate its own platform's interception event into
a platform-neutral ResourceRef, feed in this project's enabled squad plus the set
of resources OC manages, and translate the returned verdict back into its
platform's decision format. The policy itself exists exactly once; adding a hand
means writing a thin adapter, never rewriting this kernel.

Two phases, unified under one `enable`:
  · phase one (materialization, reads the roster) — at install/onboarding time,
    resources are materialized globally onto each hand's native location. Done by
    the projector/installer.
  · phase two (this kernel, reads the squad) — at runtime, narrowed to this
    project's squad; once a capability is added to the project squad, the gate
    reads it live and it takes effect immediately with no restart.
  These are two different sources answering two different questions — what exists
  in the universe, versus what this project has enabled for this hand — and they
  do not conflict.

Resource kinds, matching brain-mcp's single source:
  profile / skill / mcp are gateable at runtime.
  cc-plugin is not gated at runtime: the skills/commands/agents a plugin brings in
  are narrowed by the skill/profile gates naturally, and enabling the plugin
  itself is squad bookkeeping only.
"""
from __future__ import annotations

# kind → the plural key in squad.yaml and the local cache, mirroring brain-mcp's
# source so a change to one aligns the other.
KIND_TO_KEY = {"profile": "profiles", "skill": "skills", "mcp": "mcp", "cc-plugin": "plugins"}

# The kinds gateable at runtime (phase two). cc-plugin is deliberately excluded.
GATEABLE_KINDS = ("profile", "skill", "mcp")

# The default strength per kind, for when this project has enabled none of it:
#   profile / mcp are strict (empty means deny): the founder spawns or enables
#     explicitly, and empty means treat it as having no team. mcp in particular is
#     opt-in on purpose — a browser or remote-control capability should not be
#     available everywhere by default.
#   skill is permissive (empty means passthrough): skills mostly come bundled with
#     a role and are used implicitly by subagents without global materialization,
#     so nothing is blocked before adoption to avoid collateral damage. Once this
#     project has enabled any skill, that kind switches to deny-by-default.
# This is a policy primitive, part of the kernel, not a temporary switch — it
# expresses a deliberately different default before and after adoption.
DENY_WHEN_KIND_EMPTY = {"profile": True, "mcp": True, "skill": False}

ALLOW = "allow"
DENY = "deny"


class ResourceRef:
    """A platform-neutral reference to the resource one interception event targets.

    kind ∈ KIND_TO_KEY; name is the resource name. Translated by each hand's adapter
    from its own platform's tool call or event.
    """

    __slots__ = ("kind", "name")

    def __init__(self, kind: str, name: str):
        self.kind = kind
        self.name = name or ""

    def __repr__(self):
        return f"ResourceRef({self.kind!r}, {self.name!r})"

    def __eq__(self, other):
        return isinstance(other, ResourceRef) and (self.kind, self.name) == (other.kind, other.name)


class Verdict:
    """A policy verdict: decision ∈ {ALLOW, DENY} plus a human-readable reason, for the
    adapter to translate into its own platform's format."""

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
    """The enabled set for one kind from the squad's enabled dict; a missing key or None
    means the empty set."""
    return set((squad_enabled or {}).get(KIND_TO_KEY.get(kind, kind)) or [])


def decide(ref, squad_enabled, managed) -> Verdict:
    """The policy kernel: given a resource reference, this project's squad, and the OC
    management list, decide allow or deny.

    ref: the resource reference; None or nameless is undecidable and allows.
    squad_enabled: this project's enabled set, brain-authoritative and read by a
        hand from its local cache.
    managed: which resources OC materializes and governs, by kind — only these are
        policed.

    Priority (the core invariant: only a resource OC manages, is gateable, and this
    project has not enabled is ever blocked — non-OC tools are never touched):
      1. an ungateable kind or empty ref → ALLOW
      2. the name is not OC-managed for that kind (brain-mcp itself, a built-in
         skill, a general agent) → ALLOW
      3. the name is in this project's squad → ALLOW
      4. this kind is empty for this project and defaults permissive (skill) →
         ALLOW, not blocking before adoption
      5. everything else — OC-managed, gateable, not enabled here → DENY, treated
         as having no team
    """
    if ref is None or not ref.name or ref.kind not in GATEABLE_KINDS:
        return Verdict(ALLOW, "non-gateable")
    managed_set = set((managed or {}).get(ref.kind) or [])
    if ref.name not in managed_set:
        return Verdict(ALLOW, f"{ref.kind} '{ref.name}' 非 OC 管辖 → 放行(不干涉非 OC 资源)")
    enabled = enabled_names(squad_enabled, ref.kind)
    if ref.name in enabled:
        return Verdict(ALLOW, f"{ref.kind} '{ref.name}' 已在本项目 squad → 放行")
    if not enabled and not DENY_WHEN_KIND_EMPTY.get(ref.kind, True):
        return Verdict(ALLOW, f"{ref.kind} 本项目未采纳(squad 空)→ 放行(采纳任一后转严)")
    return Verdict(
        DENY,
        f"{ref.kind} '{ref.name}' 不在本项目 squad(用什么开什么)。"
        "先在当前 `/do` 流程里把它加入本项目 squad,再继续;就当没 team 时一律不放行。",
    )

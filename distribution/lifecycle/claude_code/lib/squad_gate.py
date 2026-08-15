#!/usr/bin/env python3
"""The CC-side platform adapter for the squad runtime gate.

A thin adapter: this file supplies only three hand-specific pieces, everything
else is shared. classify translates CC's own tool syntax into a platform-neutral
ResourceRef; emit translates a Verdict into CC's permission-decision JSON;
_oc_roles is where the profile management set comes from, since each hand's agent
library lives somewhere different.

Shared pieces, reused directly by any future hand: the policy kernel's decision,
reading the enabled squad plus the mcp/skill managed set from `.oc/`, and the
anchor-driven slug criterion.

CC tool syntax maps to kind: Agent/Task → profile, mcp__<server>__* → mcp(<server>),
Skill → skill, anything else allows. The gate reads live on every call, so
enable/disable takes effect immediately with no restart, and any exception
fail-opens.
"""
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)                                              # deployed: _shared/*.py lives alongside this file
sys.path.insert(0, os.path.normpath(os.path.join(_HERE, "..", "..", "..", "_shared")))  # source tree layout
import squad_policy as policy  # noqa: E402  the hand-neutral policy kernel
import squad_runtime as rt  # noqa: E402  hand-neutral runtime I/O, reading .oc/
from oc_project import oc_slug, oc_dir  # noqa: E402  the anchor-driven slug criterion, shared with the other gates

HOME = os.path.expanduser(os.environ.get("OC_CC_HOME", "~/.claude"))
PLUGIN_ROOT = os.path.normpath(os.path.join(_HERE, "..", ".."))
LIB = os.path.expanduser(os.environ.get("OC_CC_AGENT_LIBRARY")
                         or os.path.join(PLUGIN_ROOT, "agents"))
CACHE_DIR = os.path.join(HOME, ".oc-squad")


# ─────────────── Platform event → ResourceRef (CC tool syntax) ───────────────
def classify(tool_name, tool_input):
    """A CC PreToolUse tool → a platform-neutral ResourceRef; an ungated tool → None."""
    ti = tool_input or {}
    if tool_name in ("Agent", "Task"):
        return policy.ResourceRef("profile", ti.get("subagent_type") or "")
    if tool_name == "Skill":
        return policy.ResourceRef("skill", ti.get("skill") or ti.get("command") or "")
    if tool_name.startswith("mcp__"):
        # mcp__<server>__<tool> → the server name, an MCP client naming convention shared across hands
        server = tool_name[len("mcp__"):].split("__", 1)[0]
        return policy.ResourceRef("mcp", server)
    return None


# ─────────────── Profile management set source (CC-specific), and assembling the managed list ───────────────
def _oc_roles():
    """The profile management set: the .md names in the library the installer writes,
    CC's own path."""
    try:
        return {f[:-3] for f in os.listdir(LIB) if f.endswith(".md")}
    except OSError:
        return set()


def managed(ocdir):
    """The OC management list, {kind: set(names)}: mcp/skill read the shared team cache,
    profile reads the CC library."""
    m = rt.read_managed_resources(ocdir)   # {mcp, skill}(hand-neutral)
    m["profile"] = _oc_roles()             # the CC agents library, hand-specific
    return m


# ─────────────── Verdict → CC decision JSON ───────────────
def _emit(verdict):
    if verdict.allowed:
        sys.exit(0)   # allow is silent, letting the normal permission flow continue
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": verdict.reason,
    }}, ensure_ascii=False))
    sys.exit(0)       # the decision is expressed in JSON; even deny exits 0


def main():
    try:
        ev = json.load(sys.stdin)
    except Exception:
        sys.exit(0)   # an unparseable event allows (fail-open)
    ref = classify(ev.get("tool_name") or "", ev.get("tool_input") or {})
    if ref is None or not ref.name:
        sys.exit(0)   # an ungated tool allows
    slug = oc_slug()
    if not slug:
        # No anchor means not an OC project, so it allows without deciding, matching
        #   the other gates. Without this early exit, _oc_roles() reads the
        #   machine-level agents library regardless of anchor, so any directory that
        #   happens to call an agent sharing a name with an OC role would be denied
        #   even though it was never onboarded. This gate governs what an OC project
        #   has enabled, not whether the machine happens to have a same-named agent.
        sys.exit(0)
    ocdir = oc_dir(slug)
    squad = rt.read_enabled(ocdir, CACHE_DIR, slug)   # hand-neutral: .oc/squad.json preferred, legacy cache as fallback
    _emit(policy.decide(ref, squad, managed(ocdir)))


if __name__ == "__main__":
    main()

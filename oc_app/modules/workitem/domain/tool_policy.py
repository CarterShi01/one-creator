"""Deterministic WorkItem labels/autonomy to Runner capability policy.

This is business policy owned by the WorkItem model.  Runner only consumes
the stored projection and may narrow it for a machine lane; it must not derive
a competing policy from legacy source files.
"""
from __future__ import annotations


VERSION = 1
READ_ONLY_INTENTS = frozenset({"validate", "learn", "decide", "protect"})
READ_ONLY_KINDS = frozenset({
    "research", "experiment", "decision", "security", "compliance",
    "quality", "procurement",
})
NETWORK_INTENTS = frozenset({"learn", "communicate", "grow"})
NETWORK_KINDS = frozenset({"research", "integration", "content", "procurement"})


def compile_policy(labels, autonomy):
    """Return the normalized v1 policy persisted in ``execution_policy``."""
    labels = labels if isinstance(labels, dict) else {}
    mode = str(autonomy or "unset")
    risk = str(labels.get("risk") or "unknown")
    intent = str(labels.get("intent") or "unknown")
    kind = str(labels.get("kind") or "unknown")
    read_only = (mode != "mode-a" or risk not in {"none", "low", "medium"}
                 or intent in READ_ONLY_INTENTS or kind in READ_ONLY_KINDS)
    filesystem = "read-only" if read_only else "workspace-write"
    return {
        "version": VERSION,
        "filesystem": filesystem,
        "shell": filesystem == "workspace-write" and risk in {"none", "low", "medium"},
        "network": intent in NETWORK_INTENTS or kind in NETWORK_KINDS,
        "derived_from": {"autonomy": mode, "risk": risk, "intent": intent, "kind": kind},
    }


def valid_policy(value):
    if not isinstance(value, dict) or value.get("version") != VERSION:
        return False
    if value.get("filesystem") not in {"read-only", "workspace-write"}:
        return False
    if not isinstance(value.get("shell"), bool) or not isinstance(value.get("network"), bool):
        return False
    source = value.get("derived_from")
    return (isinstance(source, dict)
            and set(source) == {"autonomy", "risk", "intent", "kind"}
            and all(isinstance(source.get(key), str) and source.get(key) for key in source))


__all__ = ["VERSION", "compile_policy", "valid_policy"]

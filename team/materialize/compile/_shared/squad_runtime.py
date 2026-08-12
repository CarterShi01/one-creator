#!/usr/bin/env python3
"""The hand-neutral runtime I/O for the squad gate, paired with squad_policy.

squad_policy is pure policy (should this be allowed); this module is pure
reading, from `.oc/`, of the squad and management lists. Both are hand-neutral,
depending only on the per-project `.oc/` cache — every hand's gate adapter reads
the same files, so this I/O layer is shared rather than copied.

Injected: it receives an already-resolved `ocdir` and is not tied to any hand's
directory convention.

A complete gate adapter needs only three hand-specific pieces on top of this plus
squad_policy: translating this platform's events into a ResourceRef, translating
a verdict into this platform's decision format, and where the profile management
set comes from (mcp/skill are already given here).
"""
import json
import os


def read_enabled(ocdir, cache_dir=None, slug=None):
    """This project's enabled squad dict, preferring the new cache path and falling
    back to the legacy one. Neither present returns {}, and the policy kernel
    decides how an empty set is judged."""
    for path in (p for p in (
            (os.path.join(ocdir, "squad.json") if ocdir else None),
            (os.path.join(cache_dir, f"{slug}.json") if (cache_dir and slug) else None)) if p):
        try:
            return json.load(open(path, encoding="utf-8"))
        except Exception:
            continue
    return {}


def read_managed_resources(ocdir, kinds=("mcp", "skill")):
    """The OC-managed resource candidates by kind, read from the local team cache. A
    missing cache or ocdir yields empty sets for each kind, so that kind is
    unblocked and never mistakenly blocks a non-OC tool. The profile management
    set is not here, since each hand's agent library lives somewhere different."""
    out = {k: set() for k in kinds}
    if not ocdir:
        return out
    try:
        res = (json.load(open(os.path.join(ocdir, "team.json"), encoding="utf-8")) or {}).get("resources", {}) or {}
    except Exception:
        return out
    for k in kinds:
        for item in res.get(k, []) or []:
            nm = item.get("name") if isinstance(item, dict) else item
            if nm:
                out[k].add(nm)
    return out

#!/usr/bin/env python3
"""Hand-neutral local cache I/O for the Distribution squad gate."""
import json
import os


def read_enabled(ocdir, cache_dir=None, slug=None):
    for path in (path for path in (
            os.path.join(ocdir, "squad.json") if ocdir else None,
            os.path.join(cache_dir, f"{slug}.json") if cache_dir and slug else None,
    ) if path):
        try:
            with open(path, encoding="utf-8") as stream:
                return json.load(stream)
        except Exception:
            continue
    return {}


def read_managed_resources(ocdir, kinds=("mcp", "skill")):
    out = {kind: set() for kind in kinds}
    if not ocdir:
        return out
    try:
        with open(os.path.join(ocdir, "team.json"), encoding="utf-8") as stream:
            resources = (json.load(stream) or {}).get("resources", {}) or {}
    except Exception:
        return out
    for kind in kinds:
        for item in resources.get(kind, []) or []:
            name = item.get("name") if isinstance(item, dict) else item
            if name:
                out[kind].add(name)
    return out


__all__ = ["read_enabled", "read_managed_resources"]

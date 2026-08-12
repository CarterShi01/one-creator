#!/usr/bin/env python3
"""Generate the flat v1 roster view for the webui Team tab.

The webui's client-side script reads flat v1 fields directly. The v2 roster
moved those into labels/descriptor/bind, and reading them directly would collapse
the org tree into one undefined division. `role_view()` is the single source for
the v2→v1 shape, holding the selector binding engine (group inheritance plus
nearest-wins). This runs it at generation time in Python and produces
`team/.gen/roster.v1.json`, which the webui backend serves directly — the webui
never reimplements v2 binding logic in JS, avoiding declaration-vs-reality drift.

Shares its source with brain-mcp's team tools: both go through role_view, so the
cockpit and the webui see the same resolution.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TEAM = HERE                                            # walk up to team/, depth-independent
while os.path.basename(TEAM) != "team" and TEAM != os.path.dirname(TEAM):
    TEAM = os.path.dirname(TEAM)
for _s in ("model", "compile", "state"):
    sys.path.insert(0, os.path.join(TEAM, "materialize", _s))
import roster_resolver as rres  # noqa: E402
import yaml  # noqa: E402


def build(roster):
    roles = roster.get("roles", []) or []
    views = []
    for r in roles:
        if not (isinstance(r, dict) and r.get("name")):
            continue
        v = rres.role_view(r, roster)
        v["does"] = v.get("description", "")  # the frontend table column reads r.does
        views.append(v)
    # defaults is left empty: each role's plugins/skills are already fully resolved
    # by role_view, including inheritance, so the frontend falls through to the
    # already-resolved per-role fields.
    return {"team": roster.get("team", "team"), "defaults": {}, "roles": views}


def main():
    roster = yaml.safe_load(open(os.path.join(TEAM, "core", "roster.yaml"), encoding="utf-8")) or {}
    out = build(roster)
    gen_dir = os.path.join(TEAM, ".gen")
    os.makedirs(gen_dir, exist_ok=True)
    path = os.path.join(gen_dir, "roster.v1.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(f"✓ wrote {os.path.relpath(path, TEAM)} — {len(out['roles'])} roles (v1-flat via role_view)")


if __name__ == "__main__":
    main()

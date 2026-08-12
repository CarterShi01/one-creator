#!/usr/bin/env python3
"""Generate project/.gen/projects.v1.json: a flat derived view of the declaration
layer.

Every downstream consumer reads this one file instead of parsing project/core/
itself, so the normalization rules (board defaulting to the slug, exposure
defaulting to private) are written once.

The fields align with the cockpit contract's ProjectRecord, plus `description` for
the routing surface. Whether the snapshot lets description out is the egress
boundary's decision, not this view's — this file stays on the private side.

Usage: python3 project/materialize/compile/views/gen-projects-view.py
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = HERE
while os.path.basename(PROJECT) != "project" and PROJECT != os.path.dirname(PROJECT):
    PROJECT = os.path.dirname(PROJECT)
sys.path.insert(0, os.path.join(PROJECT, "materialize", "model"))
import project_resolver as pres  # noqa: E402


def build():
    views = pres.load_projects()
    out = {
        "schema_version": 1,
        "source": "project/core/<slug>.yaml",
        "projects": views,
    }
    # The area/goal layer is merged into this view rather than getting its own
    # `.gen/`: goal materializes to no hand and is only read, downstream already
    # reads this file, and a second derived file is a second place to drift.
    # Absent → the key is omitted, not []: absence means the layer does not exist
    # yet, an empty array means zero were declared.
    #
    # The quota lives on areas, so areas sort by budget descending (most important
    # first). Goals have no budget and sort by (area, slug) — equally stable, and
    # goals of one area stay together.
    areas = pres.load_areas()
    if areas is not None:
        out["areas"] = sorted(areas, key=lambda a: (-int(a.get("budget") or 0), a.get("slug") or ""))
    goals = pres.load_goals()
    if goals is not None:
        out["goals"] = sorted(goals, key=lambda g: (g.get("area") or "", g.get("slug") or ""))
    return out


def main():
    out = build()
    gen_dir = os.path.join(PROJECT, ".gen")
    os.makedirs(gen_dir, exist_ok=True)
    path = os.path.join(gen_dir, "projects.v1.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
        f.write("\n")
    pub = sum(1 for p in out["projects"] if p.get("exposure") == "public")
    na = len(out.get("areas") or []) if "areas" in out else None
    ng = len(out.get("goals") or []) if "goals" in out else None
    tail = f", {na} areas" if na is not None else ", areas 层未落地"
    tail += f", {ng} goals" if ng is not None else ", goals 层未落地"
    print(f"✓ wrote {os.path.relpath(path, PROJECT)} — {len(out['projects'])} projects ({pub} public){tail}")


if __name__ == "__main__":
    main()

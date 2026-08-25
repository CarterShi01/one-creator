#!/usr/bin/env python3
"""Generate the target-neutral Goal/Area read model.

This view owns no facts. It normalizes the Goal declaration data so
cross-domain readers do not parse YAML or borrow Project's derived view.
"""

import argparse
import json
import os
import sys

import yaml


HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", "..", "..", ".."))
CORE = HERE
OUT = os.path.join(REPO, ".gen", "oc-app-goal-declarations.v1.json")


def _rows(name, key):
    path = os.path.join(CORE, name)
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as stream:
        document = yaml.safe_load(stream) or {}
    return [dict(item or {}) for item in (document.get(key) or [])]


def load_areas():
    rows = _rows("areas.yaml", "areas")
    if rows is None:
        return None
    for row in rows:
        for key in ("why", "standard"):
            if key in row:
                row[key] = str(row.get(key) or "").strip()
        if "objects" in row:
            row["objects"] = [str(value).strip() for value in (row.get("objects") or [])]
    return rows


def load_goals():
    rows = _rows("goals.yaml", "goals")
    if rows is None:
        return None
    for row in rows:
        if "why" in row:
            row["why"] = str(row.get("why") or "").strip()
        if "success" in row:
            row["success"] = [str(value).strip() for value in (row.get("success") or [])]
    return rows


class YamlGoalDeclarationView:
    def load_areas(self):
        return load_areas()

    def load_goals(self):
        return load_goals()


def build():
    areas = load_areas()
    goals = load_goals()
    return {
        "schema_version": 1,
        "source": [
            "oc_app/modules/goal/adapters/declarations/areas.yaml",
            "oc_app/modules/goal/adapters/declarations/goals.yaml",
        ],
        "areas": sorted(areas or [], key=lambda row: (
            -int(row.get("budget") or 0), row.get("slug") or "")),
        "goals": sorted(goals or [], key=lambda row: (
            row.get("area") or "", row.get("slug") or "")),
    }


def canonical(value):
    return json.dumps(value, ensure_ascii=False, indent=2) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    expected = canonical(build())
    if args.check:
        actual = open(OUT, encoding="utf-8").read() if os.path.isfile(OUT) else ""
        if actual.replace("\r\n", "\n") != expected:
            print("ERROR generated Goal view drift: %s" % OUT)
            return 1
        print("PASS Goal view is current")
        return 0
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="\n") as stream:
        stream.write(expected)
    print("wrote %s" % os.path.relpath(OUT, REPO).replace(os.sep, "/"))
    return 0


if __name__ == "__main__":
    sys.exit(main())

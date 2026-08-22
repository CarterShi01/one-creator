#!/usr/bin/env python3
"""Import archived Goal and Project YAML declarations into the center Object DB.

The default is additive and refuses a non-empty destination. Compare never writes.
"""

import argparse
import hashlib
import json
import os
import sys
from datetime import datetime, timezone

import yaml

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BRAIN = os.path.join(REPO, "brain-mcp")
for path in (os.path.join(BRAIN, "kernel"), REPO):
    if path not in sys.path:
        sys.path.insert(0, path)

from domain import ContextConfig, default_context_config  # noqa: E402
from object_repository import ObjectRows  # noqa: E402


def _load_yaml(path):
    with open(path, encoding="utf-8") as stream:
        return yaml.safe_load(stream) or {}


def _source_rows():
    """Load the OC App declaration sources used for ObjectDB bootstrap/compare."""
    goal_core = os.path.join(REPO, "oc_app", "domains", "goal", "infrastructure", "declaration_data")
    project_core = os.path.join(REPO, "oc_app", "domains", "project", "infrastructure", "declaration_data")
    areas = [dict(row) for row in _load_yaml(os.path.join(goal_core, "areas.yaml")).get("areas", [])]
    goals = [dict(row) for row in _load_yaml(os.path.join(goal_core, "goals.yaml")).get("goals", [])]
    focus = dict(_load_yaml(os.path.join(goal_core, "focus.yaml")), id="current")
    projects = []
    for name in sorted(os.listdir(project_core)):
        if not name.endswith(".yaml") or name == "labels.yaml":
            continue
        row = dict(_load_yaml(os.path.join(project_core, name)))
        row.setdefault("status", "active")
        row.setdefault("exposure", "private")
        row.setdefault("members", [])
        projects.append(row)
    return {"area": areas, "goal": goals, "focus": [focus], "project": projects}


def _stamp(rows, imported_at):
    result = {name: [] for name in rows}
    for row in rows["area"]:
        result["area"].append(dict(row, owner_ref="principal://founder", revision=1,
                                   created_at=imported_at, updated_at=imported_at))
    for row in rows["goal"]:
        context = default_context_config(memory_scopes=("project",), inheritance=("project",))
        ContextConfig.from_mapping(context, host_kind="goal")
        result["goal"].append(dict(row, context=context, owner_ref="principal://founder",
                                   revision=1, created_at=imported_at, updated_at=imported_at))
    result["focus"].append(dict(rows["focus"][0], id="current",
                                owner_ref="principal://founder", revision=1,
                                created_at=imported_at, updated_at=imported_at))
    for row in rows["project"]:
        context = default_context_config(memory_scopes=("project",),
                                         desk_policy="explicit-refs",
                                         notebook_policy="explicit-refs",
                                         inheritance=("goals",))
        ContextConfig.from_mapping(context, host_kind="project")
        result["project"].append(dict(row, context=context,
                                      owner_ref="principal://founder", revision=1,
                                      created_at=imported_at, updated_at=imported_at))
    return result


def _canonical(row):
    ignored = {"owner_ref", "revision", "created_at", "updated_at", "context"}
    return {key: row[key] for key in sorted(row) if key not in ignored}


def _digest(rows):
    payload = [_canonical(row) for row in sorted(rows, key=lambda item: item.get("slug") or item.get("id"))]
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode("utf-8")).hexdigest()


def _report(source, target):
    report = {"ok": True, "tables": {}}
    for table in ("area", "goal", "focus", "project"):
        left = source[table]
        right = target[table]
        item = {"source_count": len(left), "target_count": len(right),
                "source_hash": _digest(left), "target_hash": _digest(right)}
        item["match"] = (item["source_count"] == item["target_count"] and
                         item["source_hash"] == item["target_hash"])
        report["tables"][table] = item
        report["ok"] = report["ok"] and item["match"]
    source_projects = {row["slug"]: row for row in source["project"]}
    target_projects = {row["slug"]: row for row in target["project"]}
    report["closed_sets"] = {
        "areas": {status: sorted(row["slug"] for row in source["area"] if row.get("status") == status)
                  for status in ("active", "paused", "archived")},
        "goals": {status: sorted(row["slug"] for row in source["goal"] if row.get("status") == status)
                  for status in ("active", "done", "dropped")},
        "projects": {status: sorted(row["slug"] for row in source["project"] if row.get("status", "active") == status)
                     for status in ("active", "paused", "archived")},
    }
    report["members_match"] = all(
        sorted(source_projects[key].get("members") or []) ==
        sorted(target_projects.get(key, {}).get("members") or []) for key in source_projects)
    report["exposure_match"] = all(
        source_projects[key].get("exposure", "private") ==
        target_projects.get(key, {}).get("exposure") for key in source_projects)
    report["goal_area_match"] = {
        row["slug"]: row.get("area") for row in source["goal"]
    } == {row["slug"]: row.get("area") for row in target["goal"]}
    report["project_goals_match"] = {
        row["slug"]: sorted(row.get("goals") or []) for row in source["project"]
    } == {row["slug"]: sorted(row.get("goals") or []) for row in target["project"]}
    report["ok"] = report["ok"] and all(report[key] for key in
                                         ("members_match", "exposure_match",
                                          "goal_area_match", "project_goals_match"))
    return report


def _target(path):
    return {table: ObjectRows(table, path=path).rows()
            for table in ("area", "goal", "focus", "project")}


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("import", "compare"))
    parser.add_argument("--db", default=os.environ.get("OC_OBJECT_DB_PATH"),
                        help="Target oc.object-db path; defaults to OC_OBJECT_DB_PATH")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    if not args.db:
        parser.error("--db or OC_OBJECT_DB_PATH is required")
    target_path = os.path.abspath(os.path.expanduser(args.db))
    source_raw = _source_rows()
    imported_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    source = _stamp(source_raw, imported_at)
    current = _target(target_path)

    if args.command == "import":
        occupied = {name: len(rows) for name, rows in current.items() if rows}
        if occupied:
            raise SystemExit("refusing non-empty destination: %s" % occupied)
        if not args.dry_run:
            keys = {"area": "slug", "goal": "slug", "focus": "id", "project": "slug"}
            for table in ("area", "goal", "focus", "project"):
                store = ObjectRows(table, path=target_path)
                for row in source[table]:
                    store.put_row(row[keys[table]], row)
            current = _target(target_path)
        else:
            current = source

    report = _report(source_raw, current)
    report["dry_run"] = bool(args.dry_run)
    report["db"] = target_path
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

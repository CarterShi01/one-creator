"""A7 shadow gate: the managed seed must match the reviewed offline Role Map.

Lowers the current static Runtime into the managed seed definition (exactly
what ``graph_admin seed`` would commit, no store or SQL) and compares it with
the Runtime surface of ``cockpit/panel/resources/role-map/current.v2.json`` by
ref: kind, name, description, parent and ordered members. Exit 0 only on zero
differences; otherwise print a bounded JSON report.

    python tools/architecture/check_managed_shadow.py
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

ROLE_MAP = ROOT / "cockpit/panel/resources/role-map/current.v2.json"
_SLOT = {"children": "child", "skills": "skill", "tools": "tool",
         "pre_process": "pre_process", "post_process": "post_process"}


def managed_view(definition, manifest) -> dict[str, dict]:
    refs = {identity: ref for ref, identity in manifest.node_ids}
    view = {}
    parents: dict[str, str] = {}
    for identity, node in definition.nodes.items():
        if node.members:
            for slot, _, child in node.members.placements():
                parents[child] = identity
    for identity, node in definition.nodes.items():
        ref = refs.get(identity, identity)
        members = ([{"ref": refs.get(child, child), "slot": _SLOT[slot]}
                    for slot, _, child in node.members.placements()] if node.members else [])
        view[ref] = {"kind": node.kind, "name": node.name, "description": node.description,
                     "parent_ref": refs.get(parents[identity]) if identity in parents else None,
                     "members": members}
    return view


def offline_view(path: Path = ROLE_MAP) -> dict[str, dict]:
    document = json.loads(path.read_text(encoding="utf-8"))
    surface = next(item for item in document["surfaces"] if item["id"] == "runtime")
    return {node["ref"]: {"kind": node["kind"], "name": node["name"], "description": node["description"],
                          "parent_ref": node["parent_ref"],
                          "members": [{"ref": m["ref"], "slot": m["slot"]} for m in node["members"]]}
            for node in surface["catalog"]["nodes"]}


def compare(managed: dict[str, dict], offline: dict[str, dict], limit: int = 50) -> dict:
    only_managed = sorted(set(managed) - set(offline))
    only_offline = sorted(set(offline) - set(managed))
    changed = []
    for ref in sorted(set(managed) & set(offline)):
        fields = [key for key in ("kind", "name", "description", "parent_ref") if managed[ref][key] != offline[ref][key]]
        a = [(m["ref"], m["slot"]) for m in managed[ref]["members"]]
        b = [(m["ref"], m["slot"]) for m in offline[ref]["members"]]
        if sorted(a) != sorted(b):
            fields.append("members")
        if fields:
            changed.append({"ref": ref, "fields": fields})
    return {"ok": not (only_managed or only_offline or changed),
            "managed_nodes": len(managed), "offline_nodes": len(offline),
            "only_managed": only_managed[:limit], "only_offline": only_offline[:limit],
            "changed": changed[:limit], "changed_total": len(changed)}


def seed_definition():
    from tools.architecture.generate_graph_seed import compile_runtime

    from oc_app.bootstrap.graph_managed import ManagedGraphSettings, ManagedOCGraph, load_seed_manifest
    from oc_app.bootstrap.graph_policy import OCHostPolicy

    compiled = compile_runtime()
    manifest = load_seed_manifest()
    never_opened = Path(tempfile.gettempdir()) / "oc-shadow-never-opened"

    def no_caller():
        raise PermissionError("shadow check has no request caller")
    graph = ManagedOCGraph(compiled, ManagedGraphSettings("managed", never_opened), OCHostPolicy(no_caller),
                           build="sha256:" + "0" * 64, locale=os.environ.get("OC_MCP_LOCALE", "zh-CN"))
    return graph.seed_definition(), manifest


def main() -> int:
    definition, manifest = seed_definition()
    report = compare(managed_view(definition, manifest), offline_view())
    print(json.dumps(report, ensure_ascii=False, indent=1))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

"""Reviewed stable identities for seeding the managed Runtime graph.

The seed manifest maps every compiled Runtime ref to a stable node ID (and every
Prompt/Resource publication to a stable publication ID). It is generated once,
reviewed and committed; afterwards IDs are NEVER regenerated for existing refs,
so renames and moves in the live graph keep identity. Re-running ``--write``
only assigns IDs to refs that appeared in source since the last review and
reports refs that disappeared; ``--check`` fails when the committed manifest
does not cover the current static application exactly.

A node that MOVES to a new ref (same Tool/Role, new path) must keep its old ID,
because user bindings copied from it carry that ID as ``binding_id``. Before
running ``--write`` for such a move, add ``old ref -> new ref`` to
``RENAMED_REFS``; the new ref then inherits the old ID and the old ref is
reported under ``renamed``, not ``removed``. Entries are harmless once the seed
holds the new ref, so they stay as a record.

    python tools/architecture/generate_graph_seed.py --check
    python tools/architecture/generate_graph_seed.py --write
"""

from __future__ import annotations

import argparse
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

SEED = ROOT / "oc_app/runtime/graph-seed.runtime.json"
SCHEMA = "oc.graph-seed/1"
GRAPH_ID = "oc.runtime.main"

# old ref -> new ref for nodes that moved; the new ref keeps the old node ID.
RENAMED_REFS: dict[str, str] = {
    # P4: the reconciliation root's session Tools moved under `agent` (ADR 0169).
    "reconciliation/list-sources": "agent/list-session-targets",
    "reconciliation/list-sessions": "agent/list-sessions",
    "reconciliation/get-reconciliation": "agent/get-session",
    "reconciliation/request-reconciliation": "agent/submit-session",
    "reconciliation/decide-reconciliation": "agent/decide-session",
    "reconciliation/resume-reconciliation": "agent/resume-session",
    # P5: Team management flattened from team/ops/{inspect,govern} onto the team root.
    **{f"team/ops/inspect/{name}": f"team/{name}" for name in (
        "inspect-team", "list-roster", "get-role", "list-resources", "scope-roster", "list-hands")},
    **{f"team/ops/govern/{name}": f"team/{name}" for name in (
        "govern-team-change", "create-draft", "list-drafts", "get-draft", "decide-draft",
        "review-draft-graph", "dispatch-draft-graph", "draft-graph-status")},
    # P12: one `automation` root. The message Tools move under automation/inbox; the
    # `information` and `resident` roots become automation/sources and automation/reports
    # (the resident/automations layer is gone).
    **{f"automation/{name}": f"automation/inbox/{name}" for name in (
        "list-messages", "get-message", "mark-message-read", "snooze-message", "acknowledge-message")},
    "information": "automation/sources",
    **{f"information/{name}": f"automation/sources/{name}" for name in (
        "list-events", "get-event", "ingest-event", "triage-event", "queue-delivery")},
    "resident": "automation/reports",
    "resident/manifest": "automation/reports/manifest",
    "resident/providers": "automation/reports/providers",
    **{f"resident/providers/{name}": f"automation/reports/providers/{name}" for name in (
        "diagnose-provider", "list", "get", "report-observation")},
    "resident/automations/definitions": "automation/reports/definitions",
    **{f"resident/automations/definitions/{name}": f"automation/reports/definitions/{name}" for name in (
        "record-automation", "list", "get", "report")},
    "resident/automations/runs": "automation/reports/runs",
    **{f"resident/automations/runs/{name}": f"automation/reports/runs/{name}" for name in (
        "list", "get", "get-output", "report")},
}


def _stable(prefix: str, key: str) -> str:
    return f"{prefix}.{hashlib.sha256(key.encode('utf-8')).hexdigest()[:20]}"


def compile_runtime():
    """Cold compile of the actual Runtime application (no SQL, no storage)."""
    from contexture.server.application import compile_application

    from oc_app.bootstrap.application import app
    from oc_app.bootstrap.graph_team import AcceptedTeamCatalog
    from oc_app.bootstrap.runtime import OcApplicationRuntime
    from oc_app.capabilities.team.declarations import hand_descriptors

    catalog = AcceptedTeamCatalog(hand_descriptors())

    with tempfile.TemporaryDirectory(prefix="oc-graph-seed-") as storage_root:
        class ColdRuntime(OcApplicationRuntime):
            def __init__(self):
                super().__init__(storage_root=storage_root, team_catalog=catalog)

        with patch.dict(os.environ, {
            "OC_RUNTIME_PROFILE": "personal",
            "OC_ACCOUNT_SESSION_SECRET": "graph-seed-generation-session-secret-32b",
        }, clear=False), patch("sqlite3.connect", side_effect=AssertionError("No business SQL")):
            return compile_application(replace(app, channels=ColdRuntime))


def current(compiled) -> tuple[list[str], list[str]]:
    refs = [ref for ref, _ in compiled.index.walk()]
    publications = [*(f"prompt:{p.name}" for p in compiled.prompts),
                    *(f"resource:{getattr(r, 'uri', getattr(r, 'name', ''))}"
                      for r in getattr(compiled, "resources", ()))]
    return refs, publications


def load() -> dict | None:
    return json.loads(SEED.read_text(encoding="utf-8")) if SEED.is_file() else None


def renamed(table: dict[str, str], known: dict[str, str], present: set[str]) -> list[tuple[str, str]]:
    """The rename entries that apply to this seed: old ref still in it, new ref new to it."""
    applied = []
    for old, new in table.items():
        if old not in known or new in known:
            continue  # already applied in an earlier --write, or never seeded
        if old in present:
            raise SystemExit(f"RENAMED_REFS: {old} still exists in the application; it did not move")
        if new not in present:
            raise SystemExit(f"RENAMED_REFS: {new} does not exist in the application")
        applied.append((old, new))
    return applied


def build(compiled, previous: dict | None, renamed_refs: dict[str, str] | None = None
          ) -> tuple[dict, list[str], list[str], list[tuple[str, str]]]:
    refs, publications = current(compiled)
    known = dict(previous["node_ids"]) if previous else {}
    known_pubs = dict(previous["publication_ids"]) if previous else {}
    present = set(refs)
    moves = renamed(RENAMED_REFS if renamed_refs is None else renamed_refs, known, present)
    for old, new in moves:
        known[new] = known.pop(old)
    added = [ref for ref in refs if ref not in known]
    removed = sorted(set(known) - present)
    nodes = [[ref, known.get(ref) or _stable("oc.rt.node", ref)] for ref in refs]
    pubs = [[key, known_pubs.get(key) or _stable("oc.rt.pub", key)] for key in publications]
    value = {"schema": SCHEMA, "dataset": "runtime", "graph_id": GRAPH_ID,
             "application_name": compiled.name, "node_ids": nodes, "publication_ids": pubs}
    return value, added, removed, moves


def manifest(value: dict):
    """The SeedManifest the managed host seeds and verifies against."""
    from oc_app.bootstrap.graph_runtime import SeedManifest

    return SeedManifest(value["dataset"], value["graph_id"], value["application_name"],
                        tuple((ref, identity) for ref, identity in value["node_ids"]),
                        tuple(identity for _, identity in value["publication_ids"]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    compiled = compile_runtime()
    previous = load()
    value, added, removed, moves = build(compiled, previous)
    ids = [identity for _, identity in value["node_ids"]]
    if len(set(ids)) != len(ids):
        raise SystemExit("duplicate stable identity; resolve before committing")
    manifest(value).validate(compiled, "runtime")
    if args.write:
        SEED.write_text(json.dumps(value, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print(json.dumps({"written": str(SEED.relative_to(ROOT)), "nodes": len(ids),
                          "added": added, "removed": removed,
                          "renamed": [f"{old} -> {new}" for old, new in moves]}, ensure_ascii=False))
        return 0
    if previous != value:
        print(json.dumps({"ok": False, "added": added, "removed": removed,
                          "renamed": [f"{old} -> {new}" for old, new in moves],
                          "hint": "review, then run --write"}, ensure_ascii=False))
        return 1
    print(json.dumps({"ok": True, "nodes": len(ids)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

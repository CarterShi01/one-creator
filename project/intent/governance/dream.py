#!/usr/bin/env python3
"""Build or validate adapter-neutral Project Intent Dream packets.

The input is a JSON export supplied by the future storage adapter: either a list
of canonical node rows or an object containing ``nodes``.  This utility never
writes the graph.  It exists so resident Hermes can consume the exact same pure
reasoning packet as Brain MCP without making Hermes an MCP client.
"""
from __future__ import annotations

import argparse
import importlib
import json
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
if REPO not in sys.path:
    sys.path.insert(0, REPO)


def _model():
    return importlib.import_module("project.intent.model")


def load_rows(path):
    with open(path, encoding="utf-8") as stream:
        document = json.load(stream)
    rows = document.get("nodes") if isinstance(document, dict) else document
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise ValueError("input must be a JSON node array or an object with nodes[]")
    return rows


def validate_result(result, packet):
    errors = []
    if not isinstance(result, dict):
        return ["dream result must be an object"]
    if result.get("protocol") != "oc.project-intent.dream/v1":
        errors.append("protocol must be oc.project-intent.dream/v1")
    if result.get("mode") != "propose-only":
        errors.append("mode must remain propose-only")
    if result.get("input_fingerprint") != packet.get("input_fingerprint"):
        errors.append("input_fingerprint is stale or missing")
    if result.get("canonical_write") not in (None, False):
        errors.append("canonical_write must be false")
    proposals = result.get("proposals")
    if not isinstance(proposals, list):
        return errors + ["proposals must be an array"]
    allowed = set(packet["proposal_schema"]["allowed_actions"])
    for index, proposal in enumerate(proposals):
        label = "proposals[%d]" % index
        if not isinstance(proposal, dict):
            errors.append("%s must be an object" % label)
            continue
        missing = [key for key in ("action", "reason", "source_refs", "confidence")
                   if key not in proposal]
        if missing:
            errors.append("%s missing %s" % (label, missing))
        if proposal.get("action") not in allowed:
            errors.append("%s has unknown action" % label)
        if proposal.get("confidence") not in ("low", "medium", "high"):
            errors.append("%s has invalid confidence" % label)
        if not isinstance(proposal.get("source_refs"), list):
            errors.append("%s.source_refs must be an array" % label)
        elif any(not isinstance(ref, str) or not ref.strip()
                 for ref in proposal.get("source_refs")):
            errors.append("%s.source_refs must contain non-empty refs" % label)
        if not str(proposal.get("reason") or "").strip():
            errors.append("%s.reason must be non-empty" % label)
    return errors


def selftest():
    model = _model()
    ref = "project-intent://one-creator/I-AAAAAAAAAAAA"
    rows = [{
        "ref": ref, "schema_version": 1, "protocol": model.PROTOCOL,
        "node_id": "I-AAAAAAAAAAAA", "project_ref": "project://one-creator",
        "kind": "intent", "title": "Keep the larger picture explicit",
        "state": "accepted", "refinement_mode": "all", "refined_by": [],
        "constrained_by": [], "supported_by": [], "conflicts_with": [],
        "supersedes": [], "ordinal": 1000, "created_by_ref": "principal://founder",
        "created_at": "2026-08-11T00:00:00Z", "updated_at": "2026-08-11T00:00:00Z",
        "revision": 1,
    }]
    packet = model.dream_packet("one-creator", rows)
    assert packet["mode"] == "propose-only"
    assert packet["graph"]["nodes"][0]["ref"] == ref
    assert any(item["type"] == "evidence-gap" for item in packet["findings"])
    good = {"protocol": packet["protocol"], "mode": "propose-only",
            "input_fingerprint": packet["input_fingerprint"],
            "canonical_write": False, "proposals": []}
    assert not validate_result(good, packet)
    bad = {**good, "input_fingerprint": "sha256:stale", "canonical_write": True}
    assert len(validate_result(bad, packet)) == 2
    print("✓ project-intent DreamPacket is deterministic and propose-only")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--project")
    parser.add_argument("--input")
    parser.add_argument("--validate-result")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.selftest:
        selftest()
        return
    if not args.project or not args.input:
        parser.error("--project and --input are required unless --selftest is used")
    model = _model()
    packet = model.dream_packet(args.project, load_rows(args.input))
    if args.validate_result:
        with open(args.validate_result, encoding="utf-8") as stream:
            result = json.load(stream)
        errors = validate_result(result, packet)
        print(json.dumps({"ok": not errors, "errors": errors}, ensure_ascii=False, indent=2))
        raise SystemExit(1 if errors else 0)
    print(json.dumps(packet, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

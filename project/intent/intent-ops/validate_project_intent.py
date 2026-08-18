#!/usr/bin/env python3
"""Validate the Project Intent protocol without requiring a storage backend."""
from __future__ import annotations

import argparse
import importlib
import os
import sys

import yaml

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
if REPO not in sys.path:
    sys.path.insert(0, REPO)


def validate_protocol():
    model = importlib.import_module("project.intent.model")
    path = os.path.join(REPO, "project", "intent", "core", "protocol.yaml")
    with open(path, encoding="utf-8") as stream:
        protocol = yaml.safe_load(stream) or {}
    errors = []
    expected = {
        "protocol": model.PROTOCOL,
        "kinds": set(model.KINDS),
        "states": set(model.STATES),
        "truth_states": set(model.TRUTH_STATES),
        "refinement_modes": set(model.REFINEMENT_MODES),
        "relations": set(model.RELATIONS),
    }
    if protocol.get("schema_version") != 1:
        errors.append("schema_version must be 1")
    if protocol.get("protocol") != expected["protocol"]:
        errors.append("protocol does not match model.PROTOCOL")
    for key in ("kinds", "relations"):
        if set((protocol.get(key) or {}).keys()) != expected[key]:
            errors.append("%s drift: %s != %s" %
                          (key, sorted((protocol.get(key) or {}).keys()), sorted(expected[key])))
    for key in ("states", "truth_states", "refinement_modes"):
        if set(protocol.get(key) or []) != expected[key]:
            errors.append("%s drift: %s != %s" %
                          (key, sorted(protocol.get(key) or []), sorted(expected[key])))
    for kind, prefix in model.KIND_PREFIX.items():
        if ((protocol.get("kinds") or {}).get(kind) or {}).get("id_prefix") != prefix:
            errors.append("kind %s prefix drift" % kind)
    for relation, allowed in model.RELATION_TARGET_KINDS.items():
        declared = (protocol.get("relations") or {}).get(relation) or {}
        if relation == "supersedes":
            if declared.get("same_kind") is not True:
                errors.append("supersedes must declare same_kind")
        elif set(declared.get("target_kinds") or []) != set(allowed):
            errors.append("relation %s target kind drift" % relation)
    storage = protocol.get("storage_contract") or {}
    if storage.get("status") != "deferred":
        errors.append("storage must remain deferred until the shared migration lands")
    if storage.get("body_wikilinks_are_edges") is not False:
        errors.append("body wikilinks must not become inferred graph edges")
    return errors


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--protocol-only", action="store_true",
                        help="validate the protocol declaration only (the default)")
    parser.parse_args()
    errors = validate_protocol()
    if errors:
        for error in errors:
            print("✗", error)
        raise SystemExit(1)
    # Persistence lives in the central Object DB (`project_intent_node`), bound
    # at brain-mcp's composition root. This validator stays protocol-only:
    # the declaration is the thing it owns, and reaching into a database to
    # check it would make a declaration-layer tool depend on a runtime.
    print("✓ project-intent protocol aligned")


if __name__ == "__main__":
    main()

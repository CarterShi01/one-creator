#!/usr/bin/env python3
"""Generate the deterministic public WorkItem contract artifact."""

import argparse
import hashlib
import json
import os
import sys


HERE = os.path.dirname(os.path.abspath(__file__))
MATERIALIZE_DIR = os.path.dirname(HERE)
WORKITEM_DIR = os.path.dirname(MATERIALIZE_DIR)
REPO_DIR = os.path.dirname(WORKITEM_DIR)
if REPO_DIR not in sys.path:
    sys.path.insert(0, REPO_DIR)

from workitem import api  # noqa: E402


CONTRACT_PATH = os.path.join(WORKITEM_DIR, ".gen", "workitem-contract.v1.json")


def canonical(value):
    return json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def build_contract():
    schema = api.manifest_schema()
    dimensions = api.label_dimensions()
    labels = {}
    for name, declaration in dimensions.items():
        labels[name] = ({"closed": True, "values": list(declaration.get("values") or [])}
                        if declaration.get("closed") else
                        {"closed": False, "maxItems": declaration.get("max_items")})
    body = {
        "schemaVersion": 1,
        "package": "one-creator-workitem",
        "idPattern": schema["$defs"]["workitemId"]["pattern"],
        "refPattern": api._WORKITEM_REF.pattern,
        "statuses": list(schema["properties"]["status"]["enum"]),
        "bindingStates": list(
            schema["properties"]["runtime"]["properties"]["binding_state"]["enum"]),
        "labels": labels,
        "manifestFields": list(schema["required"]),
        "executionPolicyFields": list(
            schema["properties"]["execution_policy"]["required"]),
    }
    digest = hashlib.sha256(json.dumps(
        body, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    body["contractSha256"] = digest
    return body


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    expected = canonical(build_contract())
    if args.check:
        actual = open(CONTRACT_PATH, encoding="utf-8").read() if os.path.isfile(CONTRACT_PATH) else ""
        if actual.replace("\r\n", "\n") != expected:
            print("ERROR generated WorkItem contract drift: %s" % CONTRACT_PATH)
            return 1
        print("PASS WorkItem contract is current")
        return 0
    os.makedirs(os.path.dirname(CONTRACT_PATH), exist_ok=True)
    with open(CONTRACT_PATH, "w", encoding="utf-8") as stream:
        stream.write(expected)
    print("wrote %s" % os.path.relpath(CONTRACT_PATH, REPO_DIR).replace("\\", "/"))
    return 0


if __name__ == "__main__":
    sys.exit(main())

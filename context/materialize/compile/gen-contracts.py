#!/usr/bin/env python3
"""Generate the deterministic Context plane contract artifact (ADR 0080 C6).

`context/.gen/context-protocol.v1.json` is what **oc-cockpit consumes** so its types are
never hand-written. Same范式 as `task/materialize/compile/gen-contracts.py`:
generate → commit → `--check` in CI so drift is caught rather than discovered.

Constructive whitelist (不 pick 就不存在):only the fields a consumer needs to render
「有哪些承载、各自什么状态、能读哪些 scheme」离开这里。`authority` / `genres_ref` / `note`
是内部落点与内部文档指针,**刻意不出**。
"""

import argparse
import hashlib
import json
import os
import sys


HERE = os.path.dirname(os.path.abspath(__file__))
MATERIALIZE_DIR = os.path.dirname(HERE)
CONTEXT_DIR = os.path.dirname(MATERIALIZE_DIR)
REPO_DIR = os.path.dirname(CONTEXT_DIR)
if REPO_DIR not in sys.path:
    sys.path.insert(0, REPO_DIR)

from context import api  # noqa: E402


CONTRACT_PATH = os.path.join(CONTEXT_DIR, ".gen", "context-protocol.v1.json")

# Exported per carrier. Anything not listed here does not leave the core.
_PUBLIC_FIELDS = ("carrier", "title", "direction", "substrate", "scope",
                  "lifecycle", "owner_model", "status")
_DIRECTIONS = ("upward", "downward", "sideways", "inward")


def _canonical(value):
    return json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def build_contract():
    carriers = []
    for record in api.carriers():
        item = {field: record[field] for field in _PUBLIC_FIELDS if field in record}
        scheme = record.get("read_scheme")
        item["read_scheme"] = scheme if isinstance(scheme, str) and scheme else None
        carriers.append(item)
    carriers.sort(key=lambda item: item["carrier"])

    body = {
        "schemaVersion": 1,
        "package": "one-creator-context",
        "directions": list(_DIRECTIONS),
        "readSchemes": sorted(api.read_schemes()),
        "carriers": carriers,
        "counts": {
            "carriers": len(carriers),
            "planned": sum(1 for item in carriers if item.get("status") == "planned"),
        },
    }
    digest = hashlib.sha256(
        json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    body["contractSha256"] = digest
    return body


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="fail if the committed artifact differs")
    args = parser.parse_args()

    errors = api.validation_errors()
    if errors:
        print("ERROR carrier registry is invalid; fix it before generating the contract:")
        for line in errors:
            print("  - %s" % line)
        return 1

    expected = _canonical(build_contract())
    if args.check:
        actual = open(CONTRACT_PATH, encoding="utf-8").read() if os.path.isfile(CONTRACT_PATH) else ""
        if actual != expected:
            print("ERROR generated contract drift: %s"
                  % os.path.relpath(CONTRACT_PATH, REPO_DIR).replace("\\", "/"))
            return 1
        print("PASS context contract is current")
        return 0

    os.makedirs(os.path.dirname(CONTRACT_PATH), exist_ok=True)
    with open(CONTRACT_PATH, "w", encoding="utf-8") as stream:
        stream.write(expected)
    print("wrote %s" % os.path.relpath(CONTRACT_PATH, REPO_DIR).replace("\\", "/"))
    return 0


if __name__ == "__main__":
    sys.exit(main())

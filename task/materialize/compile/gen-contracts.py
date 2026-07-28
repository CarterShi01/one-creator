#!/usr/bin/env python3
"""Generate deterministic Task protocol artifacts from the pinned A2A proto."""

import argparse
import json
import os
import sys


HERE = os.path.dirname(os.path.abspath(__file__))
MATERIALIZE_DIR = os.path.dirname(HERE)
TASK_DIR = os.path.dirname(MATERIALIZE_DIR)
REPO_DIR = os.path.dirname(TASK_DIR)
if REPO_DIR not in sys.path:
    sys.path.insert(0, REPO_DIR)

from task.materialize.model import a2a_contract  # noqa: E402
from task.materialize.model.extension import load_extension_schema  # noqa: E402


PROTOCOL_PATH = os.path.join(TASK_DIR, ".gen", "task-protocol.v1.json")
EXTENSION_PATH = os.path.join(TASK_DIR, ".gen", "oc-task-extension.v1.json")


def _canonical(value):
    return json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def _expected(args):
    proto = a2a_contract.read_pinned_proto(args.proto, allow_network=args.fetch)
    return {
        PROTOCOL_PATH: a2a_contract.build_protocol_artifact(proto),
        EXTENSION_PATH: load_extension_schema(),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--proto", help="path to the pinned normative a2a.proto")
    parser.add_argument("--fetch", action="store_true", help="download the pinned proto URL")
    parser.add_argument("--check", action="store_true", help="fail if committed artifacts differ")
    args = parser.parse_args()
    if not args.proto and not args.fetch:
        parser.error("one of --proto or --fetch is required")

    expected = _expected(args)
    if args.check:
        drift = []
        for path, value in expected.items():
            actual = open(path, encoding="utf-8").read() if os.path.isfile(path) else ""
            if actual != _canonical(value):
                drift.append(os.path.relpath(path, REPO_DIR))
        if drift:
            print("ERROR generated contract drift: %s" % ", ".join(drift))
            return 1
        print("PASS generated contracts are current")
        return 0

    os.makedirs(os.path.dirname(PROTOCOL_PATH), exist_ok=True)
    for path, value in expected.items():
        with open(path, "w", encoding="utf-8") as stream:
            stream.write(_canonical(value))
        print("wrote %s" % os.path.relpath(path, REPO_DIR))
    return 0


if __name__ == "__main__":
    sys.exit(main())

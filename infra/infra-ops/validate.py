#!/usr/bin/env python3
"""Validate Infra core declarations and the graph they project.

Two questions, deliberately separate:

  `validation_errors()`  is the declaration legal?   (schema + cross-table keys)
  `graph_findings()`     does the graph make sense?  (edges resolve, gaps watched)

Only the first needs `jsonschema`, which is why they are not one function. Both
are gates here: a projection nobody checks is how two `declared_in` pointers sat
broken through a whole refactor.

Gaps whose disposition is a product judgement are registered in
`known_gaps.yaml`; see `api.unregistered_findings()` for what that does and does
not excuse.

Usage:
    python3 infra/infra-ops/validate.py
"""

import os
import sys


HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

from infra import api  # noqa: E402


def check(core_dir=None):
    return api.validation_errors(core_dir)


def main(argv=None):
    args = list(argv if argv is not None else sys.argv[1:])
    core_dir = args[0] if args else None

    errors = check(core_dir)
    for error in errors:
        print("ERROR %s" % error)
    if errors:
        return 1

    new, stale = api.unregistered_findings(core_dir)
    for item in new:
        print("FINDING %s" % item)
    for item in stale:
        print("STALE   known_gaps 登记了一条已不再出现的缺口,删掉它:%s" % item)

    registered = len(api.known_gaps(core_dir))
    model = api.model(core_dir)
    print("%s Infra core (%d Machines · %d Hands · %d Components · %d 已登记缺口)" % (
        "FAIL" if (new or stale) else "PASS",
        len(model["machines"]), len(model["hands"]), len(model["components"]), registered))
    return 1 if (new or stale) else 0


if __name__ == "__main__":
    sys.exit(main())

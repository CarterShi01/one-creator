#!/usr/bin/env python3
"""Validate operational declarations and the graph they project.

Two questions, deliberately separate:

  `validation_errors()`  is the declaration legal?   (schema + cross-table keys)
  `graph_findings()`     does the graph make sense?  (edges resolve, gaps watched)

Only the first needs `jsonschema`, which is why they are not one function. Both
are gates here: a projection nobody checks is how two `declared_in` pointers sat
broken through a whole refactor.

Gaps whose disposition is a product judgement are registered in
`known_gaps.yaml`; see `OperationsDeclarationRepository.unregistered_findings()` for what that does and
not excuse.

Usage:
    python3 tools/infra/validate.py
"""

import os
import sys


REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

from oc_app.modules.operations.adapters.declarations import (  # noqa: E402
    OperationsDeclarationRepository)


def check(core_dir=None):
    return OperationsDeclarationRepository(core=core_dir).validation_errors()


def main(argv=None):
    args = list(argv if argv is not None else sys.argv[1:])
    core_dir = args[0] if args else None

    declarations = OperationsDeclarationRepository(core=core_dir)
    errors = declarations.validation_errors()
    for error in errors:
        print("ERROR %s" % error)
    if errors:
        return 1

    new, stale = declarations.unregistered_findings()
    for item in new:
        print("FINDING %s" % item)
    for item in stale:
        print("STALE   known_gaps 登记了一条已不再出现的缺口,删掉它:%s" % item)

    registered = len(declarations.known_gaps())
    model = declarations.model()
    print("%s Operations catalog (%d Machines · %d legacy Hands · %d Deployed Units · %d 已登记缺口)" % (
        "FAIL" if (new or stale) else "PASS",
        len(model["machines"]), len(model["hands"]), len(model["deployed_units"]), registered))
    return 1 if (new or stale) else 0


if __name__ == "__main__":
    sys.exit(main())

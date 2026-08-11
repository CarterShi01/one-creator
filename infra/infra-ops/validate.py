#!/usr/bin/env python3
"""Validate Infra core declarations and cross-object references."""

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
    model = api.model(core_dir)
    print("PASS Infra core (%d Machines · %d Hands · %d Components · Hermes 2-identity contract)" % (
        len(model["machines"]), len(model["hands"]), len(model["components"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())

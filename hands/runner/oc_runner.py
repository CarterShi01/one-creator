#!/usr/bin/env python3
"""Compatibility launcher installed as ``~/.oc/runner/oc_runner.py``.

``oc run`` and existing service definitions execute this stable path.  The
implementation authority is the sibling ``oc_runner`` package.
"""

import sys

from oc_runner.cli import main


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

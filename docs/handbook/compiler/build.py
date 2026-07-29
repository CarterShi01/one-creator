#!/usr/bin/env python3
"""Build or check the generated core semantic package."""
from __future__ import annotations

import argparse
import sys

from catalog import CatalogError, write_or_check


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="fail if generated files drift")
    args = parser.parse_args()
    try:
        drift = write_or_check(check=args.check)
    except CatalogError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    if args.check and drift:
        for path in drift:
            print(f"DRIFT {path}", file=sys.stderr)
        return 1
    verb = "checked" if args.check else "built"
    print(f"PASS semantic catalog {verb}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

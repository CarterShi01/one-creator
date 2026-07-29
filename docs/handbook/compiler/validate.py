#!/usr/bin/env python3
"""Validate authored Semantic Cards without writing generated outputs."""
from __future__ import annotations

import sys

from catalog import load_cards


def main() -> int:
    cards, errors = load_cards()
    if errors:
        for error in errors:
            print(error, file=sys.stderr)
        return 1
    print(f"PASS semantic cards {len(cards)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

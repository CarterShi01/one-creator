#!/usr/bin/env python3
"""Focused regression checks for the migration-ledger validator."""

from __future__ import annotations

import copy

from oc_app_ledger import initial_ledger, validate


def main() -> int:
    ledger = initial_ledger()
    assert len(ledger["items"]) == 81
    assert not validate(ledger, ready=False)
    incomplete = validate(ledger, ready=True)
    assert incomplete and "not complete" in incomplete[0]
    broken = copy.deepcopy(ledger)
    broken["items"].pop()
    assert "coverage differs" in validate(broken, ready=False)[0]
    print("oc_app ledger selftest: coverage and final-gate checks pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

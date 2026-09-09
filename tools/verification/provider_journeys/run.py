#!/usr/bin/env python3
"""Migration-only Provider integration runner; not a user E2E entry."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from provider_journeys import automation, hand, resident  # type: ignore
    from provider_journeys.lib import Harness  # type: ignore
else:
    from . import automation, hand, resident
    from .lib import Harness

REGISTRY = {
    "hand": ("GJ01", "Omnigent Workbench", hand.run),
    "automation": ("GJ02", "Task Automation", automation.run),
    "resident": ("GJ03", "Resident Hermes", resident.run),
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--journey", choices=("all", *REGISTRY), default="all")
    parser.add_argument("--mode", choices=("contract", "full"), default="contract",
                        help="contract is deterministic/no model spend; full is strict and metered")
    parser.add_argument("--report-dir", type=Path)
    parser.add_argument("--keep", action="store_true", help="retain disposable sandbox")
    parser.add_argument("--list", action="store_true")
    args = parser.parse_args(argv)
    if args.list:
        for key, (identifier, name, _fn) in REGISTRY.items():
            print(f"{key:9s} {identifier} {name}")
        return 0

    selected = list(REGISTRY) if args.journey == "all" else [args.journey]
    harness = Harness(mode=args.mode, report_dir=args.report_dir, keep=args.keep)
    for key in selected:
        _identifier, _name, function = REGISTRY[key]
        try:
            function(harness)
        except (KeyboardInterrupt, SystemExit):
            raise
        except BaseException as exc:
            # Run every selected journey. One broken mode must not hide the
            # state of the other two in the release receipt.
            print(f"  journey {key} failed: {type(exc).__name__}: {exc}", file=sys.stderr)
    return harness.finish()


if __name__ == "__main__":
    raise SystemExit(main())

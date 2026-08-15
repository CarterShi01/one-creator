#!/usr/bin/env python3
"""Compile the additive DomainSurface v2 shadow artifact."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from domain.surface_compile.catalog import compile_catalog  # noqa: E402
from domain.surface_compile.serialize import pretty_json  # noqa: E402

OUT = REPO / ".gen" / "domain-surfaces.v2.json"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--out", default=str(OUT))
    parser.add_argument("--mode", choices=("v1", "shadow", "v2"),
                        default=os.environ.get("OC_DOMAIN_SURFACE_MODE", "shadow"))
    args = parser.parse_args()
    if args.mode == "v1":
        print("· DomainSurface v2 disabled (OC_DOMAIN_SURFACE_MODE=v1)")
        return 0
    rendered = pretty_json(compile_catalog(REPO).to_dict())
    output = Path(args.out)
    if args.check:
        if not output.is_file() or output.read_text(encoding="utf-8") != rendered:
            print(f"✗ DomainSurface catalog is stale: {output}")
            return 1
        print(f"✓ DomainSurface catalog is up to date: {output.relative_to(REPO)}")
        return 0
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(rendered, encoding="utf-8")
    try:
        label = output.relative_to(REPO)
    except ValueError:
        label = output
    print(f"✓ wrote {label}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

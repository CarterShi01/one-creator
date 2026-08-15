#!/usr/bin/env python3
"""Compile or check the canonical DomainSurfaceCatalog v2 artifact."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from domain.surface_compile.catalog import compile_catalog  # noqa: E402
from domain.surface_compile.serialize import pretty_json  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--out", default=str(REPO / ".gen" / "domain-surfaces.v2.json"))
    args = parser.parse_args()
    output = Path(args.out)
    rendered = pretty_json(compile_catalog(REPO).to_dict())
    if args.check:
        if not output.is_file() or output.read_text(encoding="utf-8") != rendered:
            print(f"✗ DomainSurfaceCatalog is stale: {output}")
            return 1
        print(f"✓ DomainSurfaceCatalog is up to date: {output}")
        return 0
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(rendered, encoding="utf-8")
    print(f"✓ wrote {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

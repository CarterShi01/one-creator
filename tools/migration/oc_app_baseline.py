#!/usr/bin/env python3
"""Build and verify the immutable starting inventory for the oc_app migration.

The generated file is deliberately a *migration receipt*, not another runtime
registry.  It records exactly what the legacy DomainSurface catalog advertised
when the migration began, so removal of a legacy operation or resource cannot
be mistaken for successful migration.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
from typing import Any


REPO = Path(__file__).resolve().parents[2]
SOURCE = REPO / ".gen" / "domain-surfaces.v2.json"
OUTPUT = REPO / "tools" / "migration" / "baselines" / "oc-app-domain-surface.json"
EXPECTED_COUNTS = {"domains": 11, "operations": 53, "resources": 28, "objects": 18}


def _digest(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def _domain_name(domain: dict[str, Any]) -> str:
    ref = domain["ref"]
    prefix = "domain://"
    if not ref.startswith(prefix):
        raise ValueError(f"domain ref must start with {prefix!r}: {ref!r}")
    return ref[len(prefix):]


def inventory(source: Path = SOURCE) -> dict[str, Any]:
    """Return a normalized, intentionally small description of the legacy catalog."""

    raw = json.loads(source.read_text(encoding="utf-8"))
    domains: list[dict[str, Any]] = []
    for domain in raw["domains"]:
        domains.append(
            {
                "name": _domain_name(domain),
                "ref": domain["ref"],
                "truth": domain["truth"],
                "objects": sorted(item["ref"] for item in domain.get("objects", [])),
                "operations": sorted(item["ref"] for item in domain.get("operations", [])),
                "resources": sorted(item["ref"] for item in domain.get("resources", [])),
            }
        )
    domains.sort(key=lambda item: item["name"])
    counts = {
        "domains": len(domains),
        "operations": sum(len(domain["operations"]) for domain in domains),
        "resources": sum(len(domain["resources"]) for domain in domains),
        "objects": sum(len(domain["objects"]) for domain in domains),
    }
    if counts != EXPECTED_COUNTS:
        raise ValueError(f"legacy catalog counts changed: expected {EXPECTED_COUNTS}, got {counts}")
    return {
        "schema": "oc-app-migration/domain-surface-baseline/1",
        "source": ".gen/domain-surfaces.v2.json",
        "source_digest": _digest(source),
        "source_revision": raw.get("source_revision"),
        "counts": counts,
        "domains": domains,
    }


def _write_atomic(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="fail when the checked-in receipt differs")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    current = inventory()
    if args.check:
        if not args.output.is_file():
            print(f"missing migration baseline: {args.output.relative_to(REPO)}")
            return 1
        existing = json.loads(args.output.read_text(encoding="utf-8"))
        if existing != current:
            print(f"migration baseline drift: {args.output.relative_to(REPO)}")
            return 1
        print(f"oc_app migration baseline: {current['counts']} · up to date")
        return 0
    _write_atomic(args.output, current)
    print(f"wrote {args.output.relative_to(REPO)}: {current['counts']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

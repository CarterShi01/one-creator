#!/usr/bin/env python3
"""Publish the repo-less OC Client substrate as one immutable component."""

from __future__ import annotations

import sys
from pathlib import Path

DIST = Path(__file__).resolve().parents[1]
REPO = DIST.parent
OUT = DIST / ".gen" / "releases"

if str(DIST / "package") not in sys.path:
    sys.path.insert(0, str(DIST / "package"))

import component_release  # noqa: E402


def sources() -> dict[str, bytes]:
    payload = component_release.collect(REPO, (DIST / "client", DIST / "__init__.py"))
    return payload


def build(out: Path = OUT) -> dict[str, object]:
    return component_release.build("client", sources(), out)


if __name__ == "__main__":
    result = build()
    print(f"✓ OC Client component: {result['version']}")

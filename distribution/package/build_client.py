#!/usr/bin/env python3
"""Publish the repo-less OC Client substrate as one immutable component."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
import tempfile

DIST = Path(__file__).resolve().parents[1]
REPO = DIST.parent
OUT = DIST / ".gen" / "releases"

if str(DIST / "package") not in sys.path:
    sys.path.insert(0, str(DIST / "package"))

import managed_unit_release  # noqa: E402


def sources() -> dict[str, bytes]:
    payload = managed_unit_release.collect(REPO, (
        DIST / "client", DIST / "__init__.py",
        REPO / "hands" / "__init__.py", REPO / "hands" / "adapters",
    ))
    # This adapter belongs only to the owned native/WSL pyz, which explicitly
    # supplies desktop.runtime. The ordinary Client remains repo-less.
    payload.pop("distribution/client/product_rpc.py", None)
    return payload


def build(out: Path = OUT) -> dict[str, object]:
    return managed_unit_release.build("client", sources(), out)


def check(out: Path = OUT) -> bool:
    with tempfile.TemporaryDirectory(prefix="oc-client-release-check-") as directory:
        expected = Path(directory)
        build(expected)
        return all(
            (out / name).is_file()
            and (out / name).read_bytes() == (expected / name).read_bytes()
            for name in ("client.tar.gz", "client.manifest.json")
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.check:
        if not check():
            raise SystemExit(
                "OC Client managed-unit release is stale; run distribution/package/build_client.py"
            )
        print("✓ OC Client managed-unit release is fresh")
    else:
        result = build()
        print(f"✓ OC Client managed unit: {result['version']}")

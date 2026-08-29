#!/usr/bin/env python3
"""Publish Runner as an opaque, deterministic managed-unit release.

Distribution transports this package but never imports Runner source or folds it
into the base Agent plugin. Installation remains separate from authorization:
the installer creates ``runner.yaml`` only when absent and its default is disabled.

The packaging mechanism itself lives in Distribution
(`distribution/package/managed_unit_release.py`), shared with the Activity probe.
This file supplies only what is specific to Runner: which files ship. The applier
that installs them transactionally is the part that must never exist twice.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
import tempfile

RUNNER = Path(__file__).resolve().parents[1]
REPO = RUNNER.parents[1]
OUT = RUNNER / ".gen" / "release"

_PACKAGER = REPO / "distribution" / "package"
if str(_PACKAGER) not in sys.path:
    sys.path.insert(0, str(_PACKAGER))

import managed_unit_release  # noqa: E402


def sources() -> dict[str, bytes]:
    roots = (RUNNER / "oc_runner.py", RUNNER / "oc_runner", RUNNER / "service",
             RUNNER / "security", RUNNER / "config" / "runner.default.yaml")
    return managed_unit_release.collect(RUNNER, roots)


def build(out: Path = OUT) -> dict[str, object]:
    return managed_unit_release.build("runner", sources(), out,
                                   config_template="config/runner.default.yaml")


def check(out: Path = OUT) -> bool:
    """Prove the tracked release bytes match the current Runner sources."""
    with tempfile.TemporaryDirectory(prefix="oc-runner-release-check-") as directory:
        expected = Path(directory)
        build(expected)
        return all(
            (out / name).is_file()
            and (out / name).read_bytes() == (expected / name).read_bytes()
            for name in ("runner.tar.gz", "runner.manifest.json")
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.check:
        if not check():
            raise SystemExit(
                "Runner managed-unit release is stale; run hands/runner/package/build_release.py"
            )
        print("✓ runner managed-unit release is fresh")
    else:
        result = build()
        print(f"✓ runner managed unit: {result['version']}")

#!/usr/bin/env python3
"""Publish Runner as an opaque, deterministic component release.

Distribution transports this package but never imports Runner source or folds it
into the base Agent plugin. Installation remains separate from authorization:
the installer creates ``runner.yaml`` only when absent and its default is disabled.

The packaging mechanism itself lives in Distribution
(`distribution/package/component_release.py`), shared with the Activity probe.
This file supplies only what is specific to Runner: which files ship. The applier
that installs them transactionally is the part that must never exist twice.
"""
from __future__ import annotations

import sys
from pathlib import Path

RUNNER = Path(__file__).resolve().parents[1]
REPO = RUNNER.parent
OUT = RUNNER / ".gen" / "release"

_PACKAGER = REPO / "distribution" / "package"
if str(_PACKAGER) not in sys.path:
    sys.path.insert(0, str(_PACKAGER))

import component_release  # noqa: E402


def sources() -> dict[str, bytes]:
    roots = (RUNNER / "oc_runner.py", RUNNER / "oc_runner", RUNNER / "service",
             RUNNER / "security", RUNNER / "config" / "runner.default.yaml")
    return component_release.collect(RUNNER, roots)


def build(out: Path = OUT) -> dict[str, object]:
    return component_release.build("runner", sources(), out,
                                   config_template="config/runner.default.yaml")


if __name__ == "__main__":
    result = build()
    print(f"✓ runner component: {result['version']}")

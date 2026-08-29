#!/usr/bin/env python3
"""Publish the Activity probe as an installable component.

Why this build script lives in Distribution rather than next to the probe:
packaging and shipping are Distribution's job, and `activity/` sits below it in
the dependency order. A build script inside the observation domain would have to
import the packager from a layer above it — the same inversion this repository
refuses everywhere else.

One payload detail is deliberate:

  · The probe ships without `activity/core/scan.yaml`. Thresholds that a person
    tunes belong to the server side, which applies them when projecting; a
    machine carrying its own copy would keep answering with last quarter's
    policy long after someone changed it.
"""
from __future__ import annotations

import sys
from pathlib import Path

DIST = Path(__file__).resolve().parents[1]
REPO = DIST.parent
OUT = DIST / ".gen" / "releases"

if str(DIST / "package") not in sys.path:
    sys.path.insert(0, str(DIST / "package"))

import managed_unit_release  # noqa: E402

RUNTIME_SUPPORT = DIST / "package" / "activity_probe"
PROBE = RUNTIME_SUPPORT / "probe"
SERVICE = RUNTIME_SUPPORT / "service"


def sources() -> dict[str, bytes]:
    payload = managed_unit_release.collect(PROBE, (PROBE,))
    # The schedule units travel with the component rather than being written by
    # the installer: a unit generated at install time is one nobody can review,
    # and it drifts per machine depending on which version installed it.
    for path in sorted(SERVICE.glob("*")):
        if path.is_file():
            payload["service/%s" % path.name] = path.read_bytes()
    return payload


def build(out: Path = OUT) -> dict[str, object]:
    return managed_unit_release.build("activity", sources(), out)


if __name__ == "__main__":
    result = build()
    print(f"✓ activity probe managed unit: {result['version']}")

#!/usr/bin/env python3
"""Publish the Activity probe as an installable component.

Why this build script lives in Distribution rather than next to the probe:
packaging and shipping are Distribution's job, and `activity/` sits below it in
the dependency order. A build script inside the observation domain would have to
import the packager from a layer above it — the same inversion this repository
refuses everywhere else.

Two payload details are deliberate:

  · `mcp_client.py` is **vendored from the Runner package at build time**, not
    copied into the repository. One source file, two components; a second copy
    would let a protocol change be applied to one and not the other.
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

import component_release  # noqa: E402

RUNTIME_SUPPORT = REPO / "oc_app" / "domains" / "activity" / "runtime_support"
PROBE = RUNTIME_SUPPORT / "probe"
SERVICE = RUNTIME_SUPPORT / "service"
SHARED_CLIENT = REPO / "runner" / "oc_runner" / "mcp_client.py"
ANCHOR_POLICY = REPO / "distribution" / "lifecycle" / "policy" / "oc_project.py"


def sources() -> dict[str, bytes]:
    payload = component_release.collect(PROBE, (PROBE,))
    payload["mcp_client.py"] = SHARED_CLIENT.read_bytes()
    # The anchor policy travels with the probe for the same reason the client
    # does: one source in the repository, vendored into both consumers. Relying
    # on the Claude Code plugin having installed its own copy would make "which
    # project is this session in" depend on which *other* component happens to
    # be present — and when it is absent the probe answers "no project" for every
    # directory, silently, which is exactly what a real install revealed.
    payload["oc_project.py"] = ANCHOR_POLICY.read_bytes()
    # The schedule units travel with the component rather than being written by
    # the installer: a unit generated at install time is one nobody can review,
    # and it drifts per machine depending on which version installed it.
    for path in sorted(SERVICE.glob("*")):
        if path.is_file():
            payload["service/%s" % path.name] = path.read_bytes()
    return payload


def build(out: Path = OUT) -> dict[str, object]:
    return component_release.build("activity", sources(), out)


if __name__ == "__main__":
    result = build()
    print(f"✓ activity probe component: {result['version']}")

#!/usr/bin/env python3
"""Profile publication remains readable without a source checkout."""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path


REPO = Path(__file__).resolve().parents[2]
PROFILE = REPO / "distribution" / "profiles"
sys.path[:0] = [str(PROFILE), str(REPO)]

import api  # noqa: E402
from profile_model import AgentProfile, Requirement  # noqa: E402
from profile_release import build, write  # noqa: E402


def main() -> int:
    try:
        AgentProfile(ref="profile://business/bad", kind="business", source_ref="team://role/bad",
                     display_name="Bad", discovery_description="Bad role", routing_description="bad",
                     instructions=("content://x/y/z",), hands=(), primary_hand=None)
    except ValueError:
        pass
    else:
        raise AssertionError("profile without Hand applicability was accepted")
    try:
        Requirement("not-a-ref")
    except ValueError:
        pass
    else:
        raise AssertionError("malformed requirement reference was accepted")
    with tempfile.TemporaryDirectory(prefix="oc-profile-release-") as directory:
        release = Path(directory)
        write(build(REPO), release)
        records = api.profiles(release)
        assert records
        for record in records:
            for ref in record["identity"]["instructions"]:
                assert api.content(ref, release)
    print("Distribution profile API: repo-less release reads pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

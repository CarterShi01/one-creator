#!/usr/bin/env python3
"""Focused red/green tests for Profile model and repo-less release reads."""
from __future__ import annotations

import tempfile
import sys
import importlib.util
from pathlib import Path

PROFILE = Path(__file__).resolve().parents[1]
REPO = PROFILE.parent
for path in (PROFILE, REPO):
    sys.path.insert(0, str(path))

from profile_model import AgentProfile, Requirement  # noqa: E402
from profile_release import build, write  # noqa: E402

_spec = importlib.util.spec_from_file_location("agent_profile_public_api", PROFILE / "api.py")
api = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(api)


def main():
    try:
        AgentProfile(ref="profile://business/bad", kind="business",
                     source_ref="team://role/bad", display_name="Bad",
                     discovery_description="Bad role",
                     routing_description="bad", instructions=("content://x/y/z",),
                     hands=(), primary_hand=None)
    except ValueError:
        print("  ✓ missing Hand applicability fails closed")
    else:
        raise AssertionError("profile without Hand accepted")
    try:
        AgentProfile(ref="profile://business/verbose", kind="business",
                     source_ref="team://role/verbose", display_name="Verbose",
                     discovery_description="x" * 181,
                     routing_description="bad", instructions=("content://x/y/z",),
                     hands=("codex",), primary_hand="codex")
    except ValueError:
        print("  ✓ discovery advertisement is bounded")
    else:
        raise AssertionError("overlong discovery description accepted")
    try:
        Requirement("not-a-ref")
    except ValueError:
        print("  ✓ malformed requirement ref fails closed")
    else:
        raise AssertionError("malformed ref accepted")
    files = build(REPO)
    with tempfile.TemporaryDirectory(prefix="oc-profile-release-") as temp:
        release = Path(temp)
        write(files, release)
        profiles = api.profiles(release)
        system = {profile["ref"] for profile in profiles if profile.get("kind") == "system"}
        assert system == {
            "profile://system/activity-manager", "profile://system/goal-manager",
            "profile://system/infra-manager", "profile://system/project-intent-manager",
            "profile://system/project-manager", "profile://system/system-architect",
            "profile://system/team-builder", "profile://system/workitem-manager",
        }
        assert len(profiles) >= len(system)
        for profile in profiles:
            for ref in profile["identity"]["instructions"]:
                assert api.content(ref, release)
        print(f"  ✓ repo-less release contains {len(profiles)} readable identities and all system roles")
    print("AgentProfile selftest: all green")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

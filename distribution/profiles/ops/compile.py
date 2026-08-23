#!/usr/bin/env python3
"""Compile the AgentProfileRelease."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROFILE = Path(__file__).resolve().parents[1]
DIST = PROFILE.parent
REPO = DIST.parent
for path in (PROFILE, REPO):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from profile_release import build, drift, write  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--out", default=str(DIST / ".gen" / "profiles"))
    args = parser.parse_args()
    files = build(REPO)
    output = Path(args.out)
    if args.check:
        changed = drift(files, output)
        if changed:
            print(f"✗ AgentProfileRelease drift ({len(changed)} files): {changed[:10]}")
            return 1
        print(f"✓ AgentProfileRelease is up to date ({len(files)} files)")
        return 0
    write(files, output)
    print(f"✓ wrote AgentProfileRelease: {len(files)} files")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

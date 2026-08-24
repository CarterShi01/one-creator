#!/usr/bin/env python3
"""Mechanical ownership checks for the Hermes runtime boundary.

The legacy paths remain during the parallel topology migration, but they must
be links to the one canonical implementation.  A real directory at either
legacy path would silently recreate the split ownership this migration removes.
"""

from __future__ import annotations

import os
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]

CANONICAL = {
    ROOT / "hermes" / "build" / "agent": ROOT / "infra" / "build" / "hermes-agent",
    ROOT / "hermes" / "build" / "webui": ROOT / "infra" / "build" / "hermes-webui",
}

REQUIRED = (
    ROOT / "hermes" / "README.md",
    ROOT / "hermes" / "build" / "agent" / "Dockerfile",
    ROOT / "hermes" / "build" / "webui" / "Dockerfile",
    ROOT / "hermes" / "build" / "webui" / "patches" / "0001-pure-chat-dimension.patch",
    ROOT / "hermes" / "build" / "webui" / "patches" / "0002-pure-chat-wire-callsites.patch",
    ROOT / "ops" / "README.md",
)


def main() -> int:
    failures: list[str] = []

    for path in REQUIRED:
        if not path.is_file():
            failures.append(f"required canonical file missing: {path.relative_to(ROOT)}")

    for canonical, legacy in CANONICAL.items():
        if not canonical.is_dir():
            failures.append(f"canonical directory missing: {canonical.relative_to(ROOT)}")
            continue
        if not legacy.is_symlink():
            kind = "missing" if not legacy.exists() else "not a symlink"
            failures.append(f"legacy path {kind}: {legacy.relative_to(ROOT)}")
            continue
        if legacy.resolve() != canonical.resolve():
            failures.append(
                f"legacy path points elsewhere: {legacy.relative_to(ROOT)} -> {os.readlink(legacy)}"
            )

    if failures:
        for failure in failures:
            print(f"FAIL {failure}")
        return 1

    print("PASS Hermes runtime layout: one canonical build tree + two compatibility links")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

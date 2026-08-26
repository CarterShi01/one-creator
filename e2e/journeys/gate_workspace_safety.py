#!/usr/bin/env python3
"""Static release gate for E2E workspace isolation.

This does not attempt to prove arbitrary shell safe.  It freezes the concrete
failure modes that previously touched live repos: git restore cleanup, recursive
deletion below repository variables, live Team writes, unguarded wipe, and model
actors without sandbox/remote checks.
"""
from __future__ import annotations

import re
from pathlib import Path


E2E = Path(__file__).resolve().parents[1]


def active_shells() -> list[Path]:
    files = []
    for path in E2E.rglob("*.sh"):
        rel = path.relative_to(E2E).as_posix()
        if rel.startswith("report/") or "/archive/" in f"/{rel}":
            continue
        files.append(path)
    return sorted(files)


def code_lines(text: str) -> str:
    return "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))


def main() -> int:
    failures: list[str] = []
    for path in active_shells():
        rel = path.relative_to(E2E).as_posix()
        body = path.read_text(encoding="utf-8", errors="replace")
        code = code_lines(body)
        checks = (
            (r"\bgit\s+(?:checkout|clean|reset\s+--hard)\b", "git restore-style cleanup"),
            (r"rm\s+-rf\s+[\"']?\$(?:REPO|REPO_DIR|SOURCE_REPO)(?:/|\")", "recursive live-repo delete"),
            (r"(?:cat\s*>|>>|touch\s+|sed\s+-i).*\$(?:REPO|SOURCE_REPO)/team/", "live Team source write"),
        )
        for pattern, why in checks:
            if re.search(pattern, code):
                failures.append(f"{rel}: {why}")

        is_journey = rel.startswith("journeys/") or (
            rel.startswith("scenarios/") and rel.endswith("/journey.sh")
        )
        if is_journey and re.search(r"\b(?:claude\s+-p|codex\s+exec)\b", code):
            safe_fixture = any(token in body for token in (
                "jc_git_clone_sandbox", "git clone --quiet --no-hardlinks", "HAND_HOME",
                "make_isolated_workspace",
            ))
            if not safe_fixture:
                failures.append(f"{rel}: model execution has no isolated workspace fixture")

    wipe = (E2E / "scenarios/lib/wipe.sh").read_text(encoding="utf-8")
    for marker in ("OC_E2E_ISOLATED_HOME", "OC_E2E_SANDBOX_ROOT", "target escapes sandbox"):
        if marker not in wipe:
            failures.append(f"scenarios/lib/wipe.sh: missing destructive guard {marker}")

    for rel in ("lib/cc-mock.sh", "scenarios/lib/actor.sh", "scenarios/lib/codex-actor.sh"):
        body = (E2E / rel).read_text(encoding="utf-8")
        for marker in ("OC_E2E_SANDBOX_ROOT", "commonpath", "git -C \"$CWD\" remote"):
            if marker not in body:
                failures.append(f"{rel}: missing actor isolation marker {marker}")

    if failures:
        print("workspace safety gate: FAIL")
        for failure in failures:
            print(f"  - {failure}")
        return 1
    print(f"workspace safety gate: PASS ({len(active_shells())} active shell scripts)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

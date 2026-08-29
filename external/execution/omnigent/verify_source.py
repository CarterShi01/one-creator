#!/usr/bin/env python3
"""Fail closed unless the local Omnigent checkout matches the tracked source lock."""

from __future__ import annotations

import subprocess
from pathlib import Path

import yaml


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
CHECKOUT = REPO / "vendor" / "omnigent"


def git(*args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(CHECKOUT), *args], check=True,
        capture_output=True, text=True,
    ).stdout.strip()


def main() -> int:
    lock = yaml.safe_load((HERE / "source.lock.yaml").read_text(encoding="utf-8"))
    if not CHECKOUT.is_dir():
        raise SystemExit(
            "missing vendor/omnigent; clone the locked repository before building"
        )
    expected = str(lock["commit"])
    actual = git("rev-parse", "HEAD")
    if actual != expected:
        raise SystemExit(f"Omnigent checkout drift: expected {expected}, got {actual}")
    dirty = git("status", "--porcelain")
    if dirty:
        raise SystemExit("Omnigent checkout has local changes; refusing reproducible build")
    origin = git("remote", "get-url", "origin").removesuffix(".git")
    wanted = str(lock["repository"]).removesuffix(".git")
    if origin != wanted:
        raise SystemExit(f"Omnigent origin mismatch: expected {wanted}, got {origin}")
    print(f"PASS Omnigent source lock ({actual})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

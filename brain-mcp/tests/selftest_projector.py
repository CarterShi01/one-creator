#!/usr/bin/env python3
"""Compatibility-named gate for the Distribution v2 projector.

Historically this test drove Team's CC installer.  Projection is now a pure
Distribution responsibility, so the gate delegates to its authoritative
resolver/render/package/transaction suite and then checks the CC-native plugin
shape that Claude Code consumes.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path


REPO = Path(__file__).resolve().parents[2]
DIST = REPO / "distribution"
results: list[bool] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    results.append(bool(condition))
    print(("✅" if condition else "❌") + f" {name}" + (f" — {detail}" if detail else ""))


contract = subprocess.run(
    [sys.executable, str(DIST / "tests" / "selftest_v2.py")],
    cwd=REPO, capture_output=True, text=True)
check("Distribution v2 resolve/render/apply contract", contract.returncode == 0,
      (contract.stdout + contract.stderr)[-700:])

with tempfile.TemporaryDirectory() as td:
    out = Path(td) / "release"
    proc = subprocess.run(
        [sys.executable, str(DIST / "package" / "build_release.py"),
         "--target", "claude-code", "--out", str(out)],
        cwd=REPO, capture_output=True, text=True)
    check("Claude Code package compiles", proc.returncode == 0,
          (proc.stdout + proc.stderr)[-400:])
    unpack = Path(td) / "unpack"
    unpack.mkdir()
    if (out / "claude-code.tar.gz").is_file():
        with tarfile.open(out / "claude-code.tar.gz") as archive:
            archive.extractall(unpack, filter="data")
    package = json.loads((unpack / "package.json").read_text()) if (unpack / "package.json").is_file() else {}
    names = {item.get("path") for item in package.get("files", [])}
    check("CC package is a native plugin",
          ".claude-plugin/plugin.json" in names and ".mcp.json" in names)
    check("CC entrypoints are packaged",
          {"commands/work.md", "commands/team.md", "commands/brain.md"} <= names)
    check("CC lifecycle hooks are packaged",
          {"hooks/hooks.json", "hooks/session-start.sh", "hooks/squad-gate.sh",
           "hooks/project-gate.sh"} <= names)
    check("profiles come from Agent Profile, not Team installation state",
          any(str(name).startswith("agents/") for name in names)
          and not any("team/materialize" in str(name) for name in names))
    hook_doc = json.loads((unpack / "payload" / "hooks" / "hooks.json").read_text())
    check("Claude Code hook contract declares SessionStart and PreToolUse",
          set((hook_doc.get("hooks") or {})) == {"SessionStart", "PreToolUse"})

ok = sum(results)
print(f"\n== {ok}/{len(results)} checks passed ==")
raise SystemExit(0 if ok == len(results) else 1)

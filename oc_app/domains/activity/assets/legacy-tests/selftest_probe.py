#!/usr/bin/env python3
"""Red/green example for the machine-side probe.

The probe runs inside other people's sessions, so its failure modes matter more
than its happy path. Every case below is one of those:

  · an unreachable Brain must buffer and exit 0 — a laptop offline for an hour
    must not make a hook fail once
  · the outbox must be bounded, or one long offline stretch fills a disk
  · a beat must never claim capacity, because that is what keeps unattended work
    out of a session a person is sitting in
  · the project must come from the anchor, never from the directory name

Offline and free: the transport is stubbed, no network and no Brain.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PROBE = os.path.join(REPO, "activity", "probe")
for path in (REPO, PROBE):
    if path not in sys.path:
        sys.path.insert(0, path)

_HOME = tempfile.mkdtemp(prefix="oc-probe-")
os.environ["OC_ACTIVITY_HOME"] = _HOME
os.environ["OC_ENGINE"] = "claude-code"
os.environ["OC_MACHINE"] = "test-box"

import importlib.util                                              # noqa: E402

import transport                                                    # noqa: E402

# Loaded by path under a name of its own: the probe's entry point is
# `__main__.py`, and importing it by that name inside a test would collide with
# the test's own module identity.
_SPEC = importlib.util.spec_from_file_location(
    "oc_activity_probe", os.path.join(PROBE, "__main__.py"))
probe = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(probe)

PASSED = FAILED = 0


def check(label, condition, got=None):
    global PASSED, FAILED
    if condition:
        PASSED += 1
        print("  ✓ %s" % label)
    else:
        FAILED += 1
        print("  ✗ %s%s" % (label, "" if got is None else " — got %r" % (got,)))


def read_outbox():
    try:
        with open(transport.outbox_path(), encoding="utf-8") as stream:
            return [json.loads(line) for line in stream if line.strip()]
    except OSError:
        return []


def main():
    project_dir = os.path.join(_HOME, "work", "some-directory-name")
    os.makedirs(os.path.join(project_dir, ".oc"), exist_ok=True)
    with open(os.path.join(project_dir, ".oc", "project"), "w", encoding="utf-8") as stream:
        stream.write("monge-ai\n")

    # ── Unreachable Brain ────────────────────────────────────────────────
    code = probe.main(["beat", "--cwd", project_dir, "--force"])
    check("an unreachable Brain still exits 0", code == 0, code)
    buffered = read_outbox()
    check("the report is buffered rather than lost", len(buffered) == 1, buffered)

    arguments = buffered[0]["arguments"] if buffered else {}
    check("the seat reports itself as interactive",
          arguments.get("kind") == "interactive", arguments)
    check("an interactive seat never claims capacity",
          arguments.get("capacity") == 0 and arguments.get("active") == 0, arguments)
    check("the project comes from the anchor, not the directory name",
          arguments.get("project") == "monge-ai", arguments)
    check("the seat id carries machine and engine",
          arguments.get("node_id") == "test-box:claude-code", arguments)
    check("an undeclared machine sends no machine_ref",
          "machine_ref" not in arguments, arguments)

    # ── Throttling ───────────────────────────────────────────────────────
    probe.main(["beat", "--cwd", project_dir])
    check("a second beat inside the window sends nothing",
          len(read_outbox()) == 1, read_outbox())
    probe.main(["beat", "--cwd", project_dir, "--force"])
    check("--force overrides the window", len(read_outbox()) == 2, len(read_outbox()))

    # ── Outside a project ────────────────────────────────────────────────
    outside = os.path.join(_HOME, "not-a-project")
    os.makedirs(outside, exist_ok=True)
    probe.main(["beat", "--cwd", outside, "--force"])
    latest = read_outbox()[-1]["arguments"]
    check("outside an OC project the beat carries no project",
          "project" not in latest, latest)

    # ── The outbox is bounded ────────────────────────────────────────────
    transport.OUTBOX_LIMIT_BYTES = 400
    for _ in range(50):
        probe.main(["beat", "--cwd", project_dir, "--force"])
    size = os.path.getsize(transport.outbox_path())
    check("a long offline stretch cannot grow without bound", size <= 800, size)
    check("and the newest report survives the trim",
          read_outbox()[-1]["arguments"].get("project") == "monge-ai")

    # ── Draining ─────────────────────────────────────────────────────────
    sent = []

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def call(self, tool, arguments=None):
            sent.append((tool, arguments))
            return {"ok": True}

    transport._load_client_module = lambda: type(  # noqa: SLF001 -- test seam
        "M", (), {"McpClient": FakeClient})
    os.environ["OC_BRAIN"] = "http://brain.invalid"
    pending = len(read_outbox())
    probe.main(["beat", "--cwd", project_dir, "--force"])
    check("a reachable Brain drains the backlog and sends the new report",
          len(sent) == pending + 1, (len(sent), pending))
    check("the outbox is emptied once accepted", read_outbox() == [], read_outbox())

    # ── Diagnosis ────────────────────────────────────────────────────────
    status = probe.cmd_status(None)
    check("status reports where it points and what it holds",
          status["machine"] == "test-box" and status["brain"] == "http://brain.invalid"
          and status["buffered_reports"] == 0, status)

    # ── A broken transport still cannot break a session ──────────────────
    def explode():
        raise RuntimeError("transport is on fire")

    transport._load_client_module = explode                          # noqa: SLF001
    check("an exploding transport still exits 0",
          probe.main(["beat", "--cwd", project_dir, "--force"]) == 0)

    print("\nactivity probe selftest: %d passed · %d failed" % (PASSED, FAILED))
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Fail-closed deployment acceptance gate for the Contexture ``oc_app`` cutover.

This is intentionally read-only.  It proves that the *running* Brain MCP
containers, rather than merely the checkout's compose file, have the new
application and framework mounted and importable.  It can optionally include
Storage's existing cutover Doctor in the same JSON receipt.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONTAINERS = ("oc-brain-mcp-orchestrator", "oc-brain-mcp-cockpit-bot")
APPLICATION_MOUNT = "/one-creator/oc_app"
FRAMEWORK_MOUNT = "/opt/contexture"
STORAGE_MOUNT = "/var/lib/one-creator/storage"
EXPECTED_APPLICATION_SOURCE = (ROOT / "oc_app").resolve()
EXPECTED_FRAMEWORK_SOURCE = (ROOT.parent / "Contexture").resolve()


def _run(*command: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, text=True, capture_output=True, check=False)


def _error(result: subprocess.CompletedProcess[str]) -> str:
    return (result.stderr or result.stdout or "command failed").strip()[:500]


def _environment(inspect: dict) -> dict[str, str]:
    values = ((inspect.get("Config") or {}).get("Env") or [])
    return {key: value for item in values if "=" in item
            for key, value in [item.split("=", 1)]}


def _mount(inspect: dict, target: str) -> dict | None:
    return next((item for item in inspect.get("Mounts") or []
                 if item.get("Destination") == target), None)


def _container_report(name: str) -> dict:
    result = _run("docker", "inspect", name)
    if result.returncode:
        return {"container": name, "ok": False, "errors": [f"inspect: {_error(result)}"]}
    try:
        inspect = json.loads(result.stdout)[0]
    except (json.JSONDecodeError, IndexError) as exc:
        return {"container": name, "ok": False, "errors": [f"invalid docker inspect: {exc}"]}

    environment = _environment(inspect)
    errors: list[str] = []
    mounts: dict[str, dict | None] = {}
    for label, target, writable in (
        ("oc_app", APPLICATION_MOUNT, False),
        ("contexture", FRAMEWORK_MOUNT, False),
        ("storage", STORAGE_MOUNT, True),
    ):
        item = _mount(inspect, target)
        mounts[label] = item
        if item is None:
            errors.append(f"missing {label} mount at {target}")
        elif bool(item.get("RW")) != writable:
            mode = "writable" if writable else "read-only"
            errors.append(f"{label} mount at {target} must be {mode}")
    for label, expected in (("oc_app", EXPECTED_APPLICATION_SOURCE),
                            ("contexture", EXPECTED_FRAMEWORK_SOURCE)):
        item = mounts[label]
        if item and item.get("Source"):
            actual = Path(str(item["Source"])).resolve()
            if actual != expected:
                errors.append(f"{label} mount source is {actual}, expected current revision {expected}")
    python_path = environment.get("PYTHONPATH", "").split(":")
    if "/one-creator" not in python_path or FRAMEWORK_MOUNT not in python_path:
        errors.append("PYTHONPATH must include /one-creator and /opt/contexture")

    # ``server.py`` establishes Brain's historical flat import paths through
    # _paths.  The probe adds only that app directory so it checks precisely
    # the same bridge + application imports, without starting an MCP service.
    probe = (
        "import sys; sys.path.insert(0, '/one-creator/brain-mcp/app'); "
        "import contexture, oc_app, oc_app_bridge; "
        "from oc_app.app import app; print(len(app.roots))"
    )
    imported = _run("docker", "exec", name, "/opt/hermes/.venv/bin/python", "-c", probe)
    if imported.returncode:
        errors.append(f"Contexture/oc_app import: {_error(imported)}")
    elif imported.stdout.strip() != "11":
        errors.append(f"unexpected Contexture root count: {imported.stdout.strip()!r}")

    return {
        "container": name,
        "ok": not errors,
        "errors": errors,
        "mounts": {key: ({"source": value.get("Source"), "rw": value.get("RW")}
                           if value else None) for key, value in mounts.items()},
        "pythonpath": environment.get("PYTHONPATH"),
        "application_root_count": imported.stdout.strip() if not imported.returncode else None,
    }


def _storage_report(root: str | None, snapshot_root: str | None) -> dict:
    if not root or not snapshot_root:
        return {"checked": False, "ok": False,
                "errors": ["--storage-root and --snapshot-root are required for Storage acceptance"]}
    command = (sys.executable, str(ROOT / "storage/storage-ops/doctor.py"),
               "--storage-root", root, "--snapshot-root", snapshot_root,
               "--require-activation", "--require-backups", "--json")
    result = _run(*command)
    try:
        report = json.loads(result.stdout)
    except json.JSONDecodeError:
        return {"checked": True, "ok": False, "errors": [f"Storage Doctor: {_error(result)}"]}
    return {"checked": True, "ok": bool(report.get("ok")) and result.returncode == 0,
            "report": report}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--container", action="append", dest="containers",
                        help="Brain MCP container to verify (repeatable)")
    parser.add_argument("--storage-root", help="absolute real OC_STORAGE_ROOT for the Doctor gate")
    parser.add_argument("--snapshot-root", help="absolute Storage snapshot root for the Doctor gate")
    args = parser.parse_args(argv)
    reports = [_container_report(name) for name in (args.containers or DEFAULT_CONTAINERS)]
    storage = _storage_report(args.storage_root, args.snapshot_root)
    document = {"containers": reports, "storage": storage,
                "ok": all(item["ok"] for item in reports) and storage["ok"]}
    print(json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if document["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

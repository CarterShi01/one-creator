#!/usr/bin/env python3
"""Measure a native runtime with one stable, machine-readable contract.

Examples::

    python deployment/tests/measure_bundle.py \
      --bundle /tmp/oc/protected \
      --package-dir /tmp/oc/release \
      --output /tmp/oc/measurement.json

    python deployment/tests/measure_bundle.py \
      --bundle /opt/contextoctopus/current \
      --archive /tmp/oc-runtime.tar.xz \
      --status-file /var/lib/contextoctopus/instance/state/supervisor.json \
      --ready-url https://my-oc.example/health/live \
      --start-command-json '["sudo","systemctl","restart","contextoctopus"]'

The storage and archive measurements are always available.  Startup timing is
optional because a bundle can be measured safely on a build machine without
starting or mutating an Instance.  When requested, the command is executed
directly (never through a shell), the supervisor state is observed for each
healthy service, and the public HTTP entry is probed until it returns 200.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))


class MeasurementError(RuntimeError):
    """A requested measurement could not be completed reliably."""


def _tree(path: Path) -> tuple[dict[str, int], list[dict[str, Any]]]:
    logical = allocated = files = symlinks = 0
    largest: list[dict[str, Any]] = []
    for item in path.rglob("*"):
        try:
            info = item.lstat()
        except FileNotFoundError:
            continue
        relative = item.relative_to(path).as_posix()
        if item.is_symlink():
            symlinks += 1
        elif item.is_file():
            files += 1
            logical += info.st_size
            allocated += getattr(info, "st_blocks", 0) * 512
            largest.append({"path": relative, "bytes": info.st_size})
    largest.sort(key=lambda row: (-row["bytes"], row["path"]))
    return ({"logical_bytes": logical, "allocated_bytes": allocated,
             "file_count": files, "symlink_count": symlinks}, largest)


def measure_storage(bundle: Path) -> dict[str, Any]:
    """Return total, top-level and largest-file measurements for *bundle*."""
    if not bundle.is_dir():
        raise MeasurementError(f"bundle is not a directory: {bundle}")
    total, largest = _tree(bundle)
    sections: dict[str, Any] = {}
    for item in sorted(bundle.iterdir(), key=lambda value: value.name):
        if item.is_symlink():
            info = item.lstat()
            sections[item.name] = {"logical_bytes": 0, "allocated_bytes": 0,
                                   "file_count": 0, "symlink_count": 1,
                                   "link_bytes": info.st_size}
        elif item.is_file():
            info = item.stat()
            sections[item.name] = {
                "logical_bytes": info.st_size,
                "allocated_bytes": getattr(info, "st_blocks", 0) * 512,
                "file_count": 1,
                "symlink_count": 0,
            }
        elif item.is_dir():
            sections[item.name], _ = _tree(item)
    return {"total": total, "top_level": sections, "largest_files": largest[:30]}


def measure_archive(archive: Path) -> dict[str, Any]:
    """Measure archive bytes and a safe extraction on this machine."""
    if not archive.is_file() or archive.is_symlink():
        raise MeasurementError(f"archive is not a regular file: {archive}")
    started = time.monotonic()
    try:
        with tempfile.TemporaryDirectory(prefix="oc-measure-extract-") as scratch, \
                tarfile.open(archive) as package:
            package.extractall(scratch, filter="tar")
    except (OSError, tarfile.TarError) as error:
        raise MeasurementError(f"archive cannot be extracted: {error}") from error
    return {"path": str(archive), "bytes": archive.stat().st_size,
            "extract_seconds": round(time.monotonic() - started, 3)}


def package_bundle(bundle: Path, directory: Path) -> tuple[Path, float]:
    """Create the real server artifact once and return its elapsed time."""
    from deployment.native.release import package_runtime

    try:
        manifest = json.loads((bundle / "runtime.json").read_text(encoding="utf-8"))
        release_id = str(manifest["release_id"])
        platform = str(manifest["platform"])
        version, revision = release_id.rsplit("-", 1)
    except (OSError, ValueError, KeyError) as error:
        raise MeasurementError("bundle runtime.json is missing or malformed") from error
    if len(revision) != 12 or any(value not in "0123456789abcdef" for value in revision):
        raise MeasurementError("bundle release_id has no 12-hex source revision")
    from deployment.release_host import artifact_name
    target = directory / artifact_name(version, platform)
    if target.exists() or target.is_symlink():
        raise MeasurementError(f"refusing to replace an existing archive: {target}")
    started = time.monotonic()
    artifact = package_runtime(bundle, platform, version, directory)
    return artifact, time.monotonic() - started


def _read_state(path: Path) -> dict[str, Any] | None:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def _http_200(url: str) -> bool:
    try:
        request = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(request, timeout=2) as response:  # noqa: S310 - caller-owned URL
            return response.status == 200
    except (OSError, urllib.error.URLError):
        return False


def measure_startup(command: list[str], status_file: Path, ready_url: str,
                    *, timeout: float = 300.0) -> dict[str, Any]:
    """Run a one-shot start command and time services plus the HTTP entry."""
    if not command or not all(isinstance(value, str) and value for value in command):
        raise MeasurementError("start command must be a non-empty JSON string array")
    started = time.monotonic()
    initial = _read_state(status_file)
    initial_marker = ((initial or {}).get("pid"), (initial or {}).get("started_at"))
    process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    services: dict[str, float] = {}
    http_seconds: float | None = None
    observed_new_state = False
    deadline = started + timeout
    try:
        while time.monotonic() < deadline:
            now = time.monotonic()
            state = _read_state(status_file)
            marker = ((state or {}).get("pid"), (state or {}).get("started_at"))
            observed_new_state = observed_new_state or (state is not None and marker != initial_marker)
            rows = (state or {}).get("services") if observed_new_state else None
            if isinstance(rows, dict):
                for name, row in rows.items():
                    if isinstance(row, dict) and row.get("state") == "healthy" and name not in services:
                        services[str(name)] = round(now - started, 3)
            if observed_new_state and http_seconds is None and _http_200(ready_url):
                http_seconds = round(time.monotonic() - started, 3)
            command_finished = process.poll() is not None
            state_ready = isinstance(rows, dict) and bool(rows) and all(
                isinstance(row, dict) and row.get("state") == "healthy" for row in rows.values())
            if command_finished and state_ready and http_seconds is not None:
                break
            if command_finished and process.returncode != 0:
                break
            time.sleep(0.1)
        stdout, stderr = process.communicate(timeout=5)
    except BaseException:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
        raise
    elapsed = time.monotonic() - started
    if process.returncode != 0:
        raise MeasurementError(f"start command failed ({process.returncode}): {stderr[-500:]}")
    state = _read_state(status_file)
    rows = (state or {}).get("services")
    all_healthy = isinstance(rows, dict) and bool(rows) and all(
        isinstance(row, dict) and row.get("state") == "healthy" for row in rows.values())
    if not all_healthy or http_seconds is None:
        raise MeasurementError(f"startup did not become ready within {timeout:.1f}s")
    return {"command_seconds": round(elapsed, 3), "service_ready_seconds": services,
            "http_200_seconds": http_seconds, "stdout_tail": stdout[-500:]}


def measurement(bundle: Path, *, archive: Path | None = None,
                package_dir: Path | None = None, start_command: list[str] | None = None,
                status_file: Path | None = None, ready_url: str | None = None,
                startup_timeout: float = 300.0) -> dict[str, Any]:
    document: dict[str, Any] = {
        "schema": "contextoctopus.bundle-measurement/1",
        "bundle": str(bundle),
        "storage": measure_storage(bundle),
        "archive": None,
        "startup": None,
    }
    package_seconds = None
    if package_dir is not None:
        if archive is not None:
            raise MeasurementError("use --archive or --package-dir, not both")
        archive, package_seconds = package_bundle(bundle, package_dir)
    if archive is not None:
        document["archive"] = measure_archive(archive)
        document["archive"]["package_seconds"] = (
            round(package_seconds, 3) if package_seconds is not None else None)
    startup_values = (start_command is not None, status_file is not None, ready_url is not None)
    if any(startup_values) and not all(startup_values):
        raise MeasurementError("startup timing needs command, status file and ready URL together")
    if all(startup_values):
        document["startup"] = measure_startup(start_command or [], status_file, ready_url or "",
                                              timeout=startup_timeout)
    return document


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--package-dir", type=Path,
                        help="create and time the real release archive in this directory")
    parser.add_argument("--start-command-json",
                        help="JSON array for a one-shot command that starts or restarts the Instance")
    parser.add_argument("--status-file", type=Path, help="supervisor state JSON to observe")
    parser.add_argument("--ready-url", help="HTTP entry that must first return status 200")
    parser.add_argument("--startup-timeout", type=float, default=300.0)
    parser.add_argument("--output", type=Path)
    arguments = parser.parse_args(argv)
    try:
        command = json.loads(arguments.start_command_json) if arguments.start_command_json else None
        if command is not None and (not isinstance(command, list) or not all(
                isinstance(value, str) for value in command)):
            raise MeasurementError("--start-command-json must be a JSON string array")
        document = measurement(
            arguments.bundle.resolve(),
            archive=arguments.archive.resolve() if arguments.archive else None,
            package_dir=arguments.package_dir.resolve() if arguments.package_dir else None,
            start_command=command,
            status_file=arguments.status_file.resolve() if arguments.status_file else None,
            ready_url=arguments.ready_url,
            startup_timeout=arguments.startup_timeout,
        )
    except (MeasurementError, json.JSONDecodeError) as error:
        print(f"bundle measurement failed: {error}", file=sys.stderr)
        return 1
    rendered = json.dumps(document, indent=2, sort_keys=True) + "\n"
    if arguments.output:
        arguments.output.parent.mkdir(parents=True, exist_ok=True)
        arguments.output.write_text(rendered, encoding="utf-8")
    print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

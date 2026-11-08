#!/usr/bin/env python3
"""Publish the patched, pinned Omnigent Host runtime as a deterministic wheel."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

DIST = Path(__file__).resolve().parents[1]
REPO = DIST.parent
OUT = DIST / ".gen" / "releases"
SOURCE_DATE_EPOCH = "315532800"  # 1980-01-01, also valid for ZIP members.
BUILD_UMASK = 0o002

if str(DIST / "package") not in sys.path:
    sys.path.insert(0, str(DIST / "package"))
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

import managed_unit_release  # noqa: E402
from ops import source_manager  # noqa: E402


def _set_build_umask() -> None:
    """Keep wheel metadata independent of the release caller's umask."""
    os.umask(BUILD_UMASK)


def _source() -> tuple[source_manager.SourceLock, Path]:
    lock = next(lock for lock in source_manager.load_locks("core") if lock.id == "omnigent")
    return lock, source_manager.materialize(lock)


def sources() -> dict[str, bytes]:
    lock, source = _source()
    with tempfile.TemporaryDirectory(prefix="oc-omnigent-wheel-") as directory:
        output = Path(directory)
        environment = dict(os.environ)
        environment.update(
            OMNIGENT_SKIP_WEB_UI="true",
            SOURCE_DATE_EPOCH=SOURCE_DATE_EPOCH,
        )
        subprocess.run(
            ["uv", "build", "--quiet", "--wheel", "--out-dir", str(output), str(source)],
            check=True,
            env=environment,
            preexec_fn=_set_build_umask,
        )
        wheels = list(output.glob("omnigent-*.whl"))
        if len(wheels) != 1:
            raise RuntimeError("Omnigent build did not produce exactly one wheel")
        wheel = wheels[0]
        body = wheel.read_bytes()
        metadata = {
            "schema": "oc.omnigent-runtime/1",
            "upstream_commit": lock.commit,
            "materialization_key": lock.materialization_key,
            "wheel": wheel.name,
            "wheel_sha256": hashlib.sha256(body).hexdigest(),
        }
        return {
            wheel.name: body,
            "release.json": (json.dumps(metadata, indent=2, sort_keys=True) + "\n").encode(),
        }


def build(out: Path = OUT) -> dict[str, object]:
    return managed_unit_release.build("omnigent-runtime", sources(), out)


def check(out: Path = OUT) -> bool:
    with tempfile.TemporaryDirectory(prefix="oc-omnigent-runtime-check-") as directory:
        expected = Path(directory)
        build(expected)
        return all(
            (out / name).is_file()
            and (out / name).read_bytes() == (expected / name).read_bytes()
            for name in ("omnigent-runtime.tar.gz", "omnigent-runtime.manifest.json")
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.check:
        if not check():
            raise SystemExit(
                "Omnigent runtime release is stale; run "
                "distribution/package/build_omnigent_runtime.py"
            )
        print("✓ Omnigent runtime release is fresh")
    else:
        result = build()
        print(f"✓ Omnigent runtime managed unit: {result['version']}")

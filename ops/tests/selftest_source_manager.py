#!/usr/bin/env python3
"""Offline red/green tests for Operations source locks and materialization."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest import mock

import yaml

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ops import source_manager as sources


def run(*args: str, cwd: Path | None = None) -> str:
    return subprocess.run(
        list(args), cwd=cwd, check=True, capture_output=True, text=True
    ).stdout.strip()


def commit_fixture(path: Path) -> str:
    path.mkdir(parents=True)
    run("git", "init", "-q", cwd=path)
    run("git", "config", "user.name", "source-selftest", cwd=path)
    run("git", "config", "user.email", "source-selftest@example.invalid", cwd=path)
    (path / "hello.txt").write_text("before\n", encoding="utf-8")
    run("git", "add", "hello.txt", cwd=path)
    run("git", "commit", "-q", "-m", "fixture", cwd=path)
    run("git", "remote", "add", "origin", "https://example.invalid/source.git", cwd=path)
    return run("git", "rev-parse", "HEAD", cwd=path)


def main() -> int:
    # Exercise the real CLI selection without invoking Git or materialization.
    # Compare against declared core locks, never a fixed source count.
    core_locks = sources.load_locks("core")
    assert core_locks
    assert all("hermes" not in lock.id.lower() for lock in core_locks)
    assert all("hermes" not in path.relative_to(ROOT).as_posix().lower()
               for lock in core_locks
               for path in (lock.source_file, lock.checkout, lock.build_path, *lock.patches))
    with (
        mock.patch.object(sys, "argv", ["source_manager.py", "prepare", "--environment", "core"]),
        mock.patch.object(sources, "fetch_checkout") as fetch,
        mock.patch.object(sources, "materialize", side_effect=lambda lock: lock.build_path) as materialize,
        mock.patch.object(sources, "_run", side_effect=AssertionError("real Git is forbidden")),
    ):
        assert sources.main() == 0
    assert fetch.call_args_list == [mock.call(lock) for lock in core_locks]
    assert materialize.call_args_list == [mock.call(lock) for lock in core_locks]

    original = (sources.ROOT, sources.ENVIRONMENTS, sources.BUILD_ROOT)
    with tempfile.TemporaryDirectory(prefix="oc-source-selftest-", dir="/tmp") as raw:
        root = Path(raw)
        (root / "ops" / "environments").mkdir(parents=True)
        (root / "locks").mkdir()
        (root / "patches").mkdir()
        checkout = root / "vendor" / "fixture"
        commit = commit_fixture(checkout)
        patch = root / "patches" / "change.patch"
        (checkout / "hello.txt").write_text("after\n", encoding="utf-8")
        patch.write_text(run("git", "diff", cwd=checkout) + "\n", encoding="utf-8")
        run("git", "checkout", "--", "hello.txt", cwd=checkout)

        lock_path = root / "locks" / "fixture.source.lock.yaml"
        lock_path.write_text(yaml.safe_dump({
            "schema_version": 1,
            "id": "fixture",
            "repository": "https://example.invalid/source.git",
            "commit": commit,
            "checkout": "vendor/fixture",
            "patches": ["patches/change.patch"],
        }, sort_keys=False), encoding="utf-8")
        (root / "ops" / "environments" / "test.yaml").write_text(
            yaml.safe_dump({"source_locks": ["locks/fixture.source.lock.yaml"]}),
            encoding="utf-8",
        )

        sources.ROOT = root
        sources.ENVIRONMENTS = root / "ops" / "environments"
        sources.BUILD_ROOT = root / ".gen" / "build-sources"
        locks = sources.load_locks("test")
        assert len(locks) == 1
        source = locks[0]
        sources.validate_checkout(source)
        built = sources.materialize(source)
        assert (built / "hello.txt").read_text(encoding="utf-8") == "after\n"
        assert (checkout / "hello.txt").read_text(encoding="utf-8") == "before\n"
        marker = json.loads((built / ".oc-source.json").read_text(encoding="utf-8"))
        assert marker["commit"] == commit
        assert sources.materialize(source) == built

        bad_patch = root / "patches" / "bad.patch"
        bad_patch.write_text(patch.read_text(encoding="utf-8").replace("before", "missing"), encoding="utf-8")
        broken = sources.SourceLock(
            id="broken",
            repository=source.repository,
            commit=source.commit,
            checkout=source.checkout,
            patches=(bad_patch,),
            source_file=source.source_file,
        )
        try:
            sources.materialize(broken)
        except subprocess.CalledProcessError:
            pass
        else:
            raise AssertionError("non-applicable patch was accepted")

        (checkout / "hello.txt").write_text("dirty\n", encoding="utf-8")
        try:
            sources.validate_checkout(source)
        except sources.SourceError as error:
            assert "local changes" in str(error)
        else:
            raise AssertionError("dirty checkout was accepted")

    sources.ROOT, sources.ENVIRONMENTS, sources.BUILD_ROOT = original
    print("Source manager selftest: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

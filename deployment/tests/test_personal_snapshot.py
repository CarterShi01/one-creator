from __future__ import annotations

import argparse
import contextlib
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import deployment.personal_snapshot as personal_snapshot
from deployment.personal_snapshot import PersonalSnapshotError, _helper_command
from deployment.personal_snapshot_helper import archive, restore, rollback


def _fixture(root: Path) -> None:
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    root.chmod(0o700)
    for relative in (
        "data/oc/content", "data/kanboard", "data/omnigent/postgres",
        "data/prefect/postgres", "config", "state", "backups/snapshots",
    ):
        path = root / relative
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
    (root / "data/oc/content/example.txt").write_text("original", encoding="utf-8")
    (root / "config/personal-secrets.json").write_text("{}", encoding="utf-8")
    (root / "state/instance.json").write_text("{}", encoding="utf-8")


def test_whole_instance_snapshot_restore_and_rollback(tmp_path: Path) -> None:
    _fixture(tmp_path)
    snapshot_id = "1" * 32
    restore_id = "2" * 32
    target = tmp_path / "backups/snapshots" / f"{snapshot_id}.tar.gz"
    captured = archive(argparse.Namespace(
        root=str(tmp_path), archive=str(target), instance_id="3" * 32,
        release_id="fixture-release", operation_id=snapshot_id,
        created_at="2026-11-08T12:00:00Z", owner_uid=os.geteuid(),
        owner_gid=os.getegid(),
    ))
    assert captured["ok"] is True
    assert captured["file_count"] == 3

    content = tmp_path / "data/oc/content/example.txt"
    content.write_text("mutated", encoding="utf-8")
    restored = restore(argparse.Namespace(
        root=str(tmp_path), archive=str(target), instance_id="3" * 32,
        release_id="fixture-release", operation_id=restore_id,
        expected_sha256=captured["archive_sha256"],
    ))
    assert restored["ok"] is True
    assert content.read_text(encoding="utf-8") == "original"

    rolled_back = rollback(argparse.Namespace(root=str(tmp_path), operation_id=restore_id))
    assert rolled_back["rolled_back"] is True
    assert content.read_text(encoding="utf-8") == "mutated"


def test_helper_has_only_the_capabilities_needed_for_provider_owned_files(tmp_path: Path) -> None:
    release = SimpleNamespace(images=[{
        "name": "oc-app",
        "reference": "oc.enjoyapier.cloud/contextoctopus/personal/oc-app@sha256:" + "a" * 64,
    }])
    command = _helper_command(Path("/usr/bin/docker"), tmp_path, release, ("_archive",))
    assert command.count("--cap-drop") == 1
    assert command[command.index("--cap-drop") + 1] == "ALL"
    capabilities = {
        command[index + 1]
        for index, value in enumerate(command)
        if value == "--cap-add"
    }
    assert capabilities == {"DAC_READ_SEARCH", "DAC_OVERRIDE", "CHOWN", "FOWNER"}
    assert "no-new-privileges" in command
    assert command[command.index("--network") + 1] == "none"
    assert "--read-only" in command


def test_enter_failure_after_stop_still_resumes_stack(tmp_path: Path) -> None:
    _fixture(tmp_path)
    docker = Path("/usr/bin/docker")
    if not docker.is_file():
        return
    release = SimpleNamespace(
        release_id="fixture-release",
        root=tmp_path,
        images=[{"name": "oc-app", "reference": "fixture"}],
    )
    instance = {"instance_id": "3" * 32, "current_release_id": release.release_id}
    calls: list[str] = []
    original_current = personal_snapshot._current
    original_maintenance = personal_snapshot.personal_writer_maintenance
    original_lock = personal_snapshot.maintenance_lock
    original_require_receipt = personal_snapshot.require_receipt_absent

    def maintenance(action, *_args, **_kwargs):
        calls.append(action)
        if action == "enter":
            raise RuntimeError("post-stop-observation-failed")
        return {"state": "resumed"}

    personal_snapshot._current = lambda _root: (instance, release)
    personal_snapshot.personal_writer_maintenance = maintenance
    personal_snapshot.maintenance_lock = lambda _root: contextlib.nullcontext()
    personal_snapshot.require_receipt_absent = lambda _root, _name: None
    try:
        try:
            personal_snapshot.create_personal_snapshot(
                tmp_path,
                operation_id="4" * 32,
                created_at="2026-11-08T12:00:00Z",
                docker=docker,
                apply=True,
            )
        except PersonalSnapshotError as error:
            assert str(error) == "snapshot-failed"
        else:
            raise AssertionError("failed maintenance entry was accepted")
    finally:
        personal_snapshot._current = original_current
        personal_snapshot.personal_writer_maintenance = original_maintenance
        personal_snapshot.maintenance_lock = original_lock
        personal_snapshot.require_receipt_absent = original_require_receipt
    assert calls == ["enter", "exit"]


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="contextoctopus-snapshot-test-") as raw:
        root = Path(raw)
        test_whole_instance_snapshot_restore_and_rollback(root)
        test_helper_has_only_the_capabilities_needed_for_provider_owned_files(root)
        test_enter_failure_after_stop_still_resumes_stack(root / "resume")
    print("ContextOctopus whole-instance snapshot selftest: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

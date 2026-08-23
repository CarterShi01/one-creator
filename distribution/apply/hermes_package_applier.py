#!/usr/bin/env python3
"""Repo-less transactional adapter for a Hermes Provider Home.

Distribution owns SOUL/profile/distribution/skill content.  Runtime databases,
sessions, memories, credentials and local additions remain user-owned.  The
adapter merges only declared config override keys into an existing profile and
uses Hermes' native profile command for creation/validation when available.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

import yaml


HERE = Path(__file__).resolve().parent


def sha(body: bytes) -> str:
    return "sha256:" + hashlib.sha256(body).hexdigest()


def read_json(path: Path, default=None):
    return json.loads(path.read_text()) if path.is_file() else default


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    os.replace(temp, path)


def pending_path(state: Path) -> Path:
    return state.with_name(state.name + ".pending.json")


def safe_rel(value: str) -> str:
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts or not path.parts:
        raise RuntimeError(f"unsafe package path: {value}")
    return path.as_posix()


def materialized_records(manifest: dict) -> list[dict]:
    return [dict(item) for item in manifest.get("files", [])
            if not item["path"].endswith("/config.overrides.yaml")]


def profile_names(records: list[dict]) -> list[str]:
    return sorted({item["path"].split("/", 2)[1] for item in records
                   if item["path"].startswith("profiles/")})


def healthy(state: dict, root: Path) -> bool:
    if not all((root / item["path"]).is_file()
               and sha((root / item["path"]).read_bytes()) == item["digest"]
               for item in state.get("owned_files", [])):
        return False
    for profile, expected in (state.get("managed_config") or {}).items():
        path = root / "profiles" / profile / "config.yaml"
        actual = yaml.safe_load(path.read_text()) or {} if path.is_file() else {}
        if not _contains(actual, expected):
            return False
    return True


def _contains(actual, expected, path: tuple[str, ...] = ()) -> bool:
    # MCP registrations are a compiled capability surface, not an additive
    # user preference. Exact comparison ensures a removed server is repaired
    # on the next apply instead of surviving forever as a stale authority.
    if path == ("mcp_servers",):
        return actual == expected
    if isinstance(expected, dict):
        return isinstance(actual, dict) and all(
            key in actual and _contains(actual[key], value, path + (str(key),))
            for key, value in expected.items())
    return actual == expected


def _merge(base: dict, override: dict, path: tuple[str, ...] = ()) -> dict:
    out = dict(base)
    for key, value in override.items():
        child_path = path + (str(key),)
        if child_path == ("mcp_servers",):
            out[key] = dict(value)
        elif isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value, child_path)
        else:
            out[key] = value
    return out


def _run_hermes(root: Path, *args: str) -> None:
    env = {**os.environ, "HERMES_HOME": str(root)}
    executable = os.environ.get("OC_HERMES_BIN") or shutil.which("hermes")
    if not executable:
        raise RuntimeError("Hermes CLI not found; set OC_HERMES_BIN or use --native-mode skip")
    result = subprocess.run([executable, *args], env=env, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(f"hermes {' '.join(args)} failed: {(result.stderr or result.stdout)[-500:]}")


def prepare(root: Path, state: Path, *, adopt: bool, native_mode: str,
            fail_after: int | None = None) -> str:
    root = root.resolve(); state = state.resolve(); pending = pending_path(state)
    manifest = read_json(HERE / "package.json", {})
    previous = read_json(state, {})
    if pending.is_file():
        receipt = read_json(pending, {})
        if receipt.get("release_digest") == manifest.get("release_digest"):
            return "prepared"
        raise RuntimeError(f"unfinished different release exists: {pending}")
    if previous.get("release_digest") == manifest.get("release_digest") and healthy(previous, root):
        return "noop"

    records = materialized_records(manifest)
    for item in records:
        item["path"] = safe_rel(item["path"])
    desired = {item["path"] for item in records}
    old_owned = {item["path"] for item in previous.get("owned_files", [])}
    conflicts = sorted(path for path in desired
                       if (root / path).exists() and path not in old_owned)
    if conflicts and not adopt:
        raise RuntimeError(f"refuse to overwrite unowned Hermes files: {conflicts}")

    state.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix="oc-hermes-stage-", dir=str(state.parent)))
    backup = Path(tempfile.mkdtemp(prefix="oc-hermes-backup-", dir=str(state.parent)))
    stale = sorted(old_owned - desired)
    profiles = profile_names(records)
    config_paths = [f"profiles/{name}/config.yaml" for name in profiles]
    all_backup = sorted(desired | set(stale) | set(config_paths))
    absent = []
    try:
        for item in manifest.get("files", []):
            rel = safe_rel(item["path"])
            source = HERE / "payload" / rel
            if not source.is_file() or sha(source.read_bytes()) != item["digest"]:
                raise RuntimeError(f"payload digest mismatch: {rel}")
            destination = stage / rel
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
        for rel in all_backup:
            source = root / rel
            if source.is_file():
                destination = backup / rel
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, destination)
            else:
                absent.append(rel)
        created_profiles = [name for name in profiles if not (root / "profiles" / name).is_dir()]
        managed_config = {}
        for name in profiles:
            override_path = stage / "profiles" / name / "config.overrides.yaml"
            managed_config[name] = yaml.safe_load(override_path.read_text()) or {}
        desired_state = {
            "schema": "oc.installed-state/1", "target": "hermes", "scope": "user",
            "release_digest": manifest["release_digest"], "adapter_version": 2,
            "profiles": manifest["profiles"], "owned_files": records,
            "mcp_servers": manifest["mcp_servers"],
            # Baked in so removal needs the ledger and nothing else. See apply/uninstall.py.
            "runtime_paths": manifest.get("runtime_paths", []),
            "managed_config": managed_config, "native_status": "validated",
            "applied_at": datetime.now(timezone.utc).isoformat(),
        }
        receipt = {
            "schema": "oc.install-pending/1", "root": str(root), "state": str(state),
            "release_digest": manifest["release_digest"], "backup": str(backup),
            "replaced": sorted(desired), "stale": stale, "config_paths": config_paths,
            "absent": absent, "created_profiles": created_profiles,
            "desired_state": desired_state,
        }
        atomic_json(pending, receipt)

        for name in created_profiles:
            if native_mode == "auto":
                _run_hermes(root, "profile", "install", str(stage / "profiles" / name),
                            "--name", name, "--force", "-y")
            else:
                (root / "profiles" / name).mkdir(parents=True, exist_ok=True)
        for index, item in enumerate(records, 1):
            destination = root / item["path"]
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(stage / item["path"], destination)
            if fail_after is not None and index >= fail_after:
                raise RuntimeError("injected Hermes apply failure")
        for name, override in managed_config.items():
            config_path = root / "profiles" / name / "config.yaml"
            base = yaml.safe_load(config_path.read_text()) or {} if config_path.is_file() else {}
            config_path.write_text(yaml.safe_dump(_merge(base, override),
                                                  allow_unicode=True, sort_keys=False))
        for rel in stale:
            path = root / rel
            if path.is_file():
                path.unlink()
        if native_mode == "auto":
            for name in profiles:
                _run_hermes(root, "profile", "info", name)
        return "prepared"
    except Exception:
        if pending.is_file():
            rollback(root, state)
        else:
            shutil.rmtree(backup, ignore_errors=True)
        raise
    finally:
        shutil.rmtree(stage, ignore_errors=True)


def _receipt(root: Path, state: Path):
    pending = pending_path(state.resolve())
    receipt = read_json(pending)
    if not isinstance(receipt, dict) or Path(receipt.get("root", "")).resolve() != root.resolve():
        raise RuntimeError("missing or mismatched Hermes pending receipt")
    return pending, receipt


def _discard(receipt: dict, state: Path) -> None:
    backup = Path(receipt["backup"]).resolve()
    if backup.parent != state.parent.resolve() or not backup.name.startswith("oc-hermes-backup-"):
        raise RuntimeError(f"unsafe Hermes backup path: {backup}")
    shutil.rmtree(backup, ignore_errors=True)


def commit(root: Path, state: Path) -> str:
    pending, receipt = _receipt(root, state)
    desired = receipt["desired_state"]
    if not healthy(desired, root.resolve()):
        raise RuntimeError("cannot commit unhealthy Hermes tree")
    atomic_json(state.resolve(), desired)
    remover = HERE / "uninstall.py"
    if remover.is_file():   # an installation that cannot be removed offline is not fully installed
        shutil.copy2(remover, state.resolve().parent / "uninstall.py")
        (state.resolve().parent / "uninstall.py").chmod(0o755)
    _discard(receipt, state.resolve()); pending.unlink()
    return "applied"


def rollback(root: Path, state: Path) -> str:
    pending, receipt = _receipt(root, state)
    root = root.resolve(); backup = Path(receipt["backup"]).resolve()
    for rel in reversed([*receipt.get("replaced", []), *receipt.get("config_paths", [])]):
        destination, old = root / rel, backup / rel
        if old.is_file():
            destination.parent.mkdir(parents=True, exist_ok=True); os.replace(old, destination)
        elif destination.is_file():
            destination.unlink()
    for rel in receipt.get("stale", []):
        destination, old = root / rel, backup / rel
        if old.is_file():
            destination.parent.mkdir(parents=True, exist_ok=True); os.replace(old, destination)
    for name in receipt.get("created_profiles", []):
        profile = root / "profiles" / name
        if profile.parent == root / "profiles" and profile.is_dir():
            shutil.rmtree(profile)
    _discard(receipt, state.resolve()); pending.unlink()
    return "rolled-back"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True); parser.add_argument("--state", required=True)
    parser.add_argument("--phase", choices=("prepare", "commit", "rollback", "all"), default="all")
    parser.add_argument("--adopt", action="store_true")
    parser.add_argument("--native-mode", choices=("auto", "skip"),
                        default=os.environ.get("OC_HERMES_NATIVE_MODE", "auto"))
    parser.add_argument("--fail-after", type=int)
    args = parser.parse_args(); root = Path(args.root); state = Path(args.state)
    if args.phase == "prepare":
        result = prepare(root, state, adopt=args.adopt, native_mode=args.native_mode,
                         fail_after=args.fail_after)
    elif args.phase == "commit": result = commit(root, state)
    elif args.phase == "rollback": result = rollback(root, state)
    else:
        result = prepare(root, state, adopt=args.adopt, native_mode=args.native_mode,
                         fail_after=args.fail_after)
        if result == "prepared":
            try: result = commit(root, state)
            except Exception:
                rollback(root, state); raise
    print(result)


if __name__ == "__main__":
    main()

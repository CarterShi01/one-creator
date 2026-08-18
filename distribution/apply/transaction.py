"""Owned-file transaction with atomic commit, no-op and rollback."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from model.installed_state import InstalledState


def _runtime_paths(target: str) -> tuple[dict, ...]:
    """Removal's declaration, read from the descriptor at install time."""
    try:
        import loader as target_loader
    except ImportError:
        return ()
    section = target_loader.load(target).get("uninstall") or {}
    return tuple(section.get("runtime_paths") or ())


def apply(plan, target_root: Path, state_path: Path, fail_after: int | None = None):
    target_root = target_root.resolve()
    state_path = state_path.resolve()
    previous = json.loads(state_path.read_text()) if state_path.is_file() else None
    if previous and previous.get("release_digest") == plan.release_digest and _healthy(previous, target_root):
        return "noop"
    previous_owned = {item["path"] for item in (previous or {}).get("owned_files", [])}
    desired = {item.path for item in plan.files}
    conflicts = [p for p in desired if (target_root / p).exists() and p not in previous_owned]
    if conflicts:
        raise RuntimeError(f"refuse to overwrite unowned files: {sorted(conflicts)}")
    stage = Path(tempfile.mkdtemp(prefix="oc-stage-", dir=str(state_path.parent)))
    backup = Path(tempfile.mkdtemp(prefix="oc-backup-", dir=str(state_path.parent)))
    changed = []
    try:
        for item in plan.files:
            p = stage / item.path
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(item.body); p.chmod(item.mode)
        for index, item in enumerate(plan.files):
            dst = target_root / item.path
            if dst.exists():
                old = backup / item.path; old.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(dst, old)
            dst.parent.mkdir(parents=True, exist_ok=True)
            os.replace(stage / item.path, dst)
            changed.append(item.path)
            if fail_after is not None and index + 1 >= fail_after:
                raise RuntimeError("injected apply failure")
        for stale in sorted(previous_owned - desired):
            p = target_root / stale
            if p.is_file(): p.unlink()
        owned = tuple({"path": item.path, "digest": _sha(item.body), "owner": item.owner}
                      for item in plan.files)
        state = InstalledState(plan.target, plan.scope, plan.release_digest, plan.profiles,
                               owned, tuple(s["ref"] for s in plan.mcp_servers),
                               datetime.now(timezone.utc).isoformat(),
                               _runtime_paths(plan.target))
        state_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = state_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(state.to_dict(), ensure_ascii=False, indent=2, sort_keys=True)+"\n")
        os.replace(tmp, state_path)
        return "applied"
    except Exception:
        for rel in reversed(changed):
            dst, old = target_root / rel, backup / rel
            if old.exists():
                dst.parent.mkdir(parents=True, exist_ok=True); os.replace(old, dst)
            elif dst.exists(): dst.unlink()
        raise
    finally:
        shutil.rmtree(stage, ignore_errors=True); shutil.rmtree(backup, ignore_errors=True)


def doctor(state_path: Path, target_root: Path):
    if not state_path.is_file(): return {"ok": False, "reason": "not-installed"}
    state = json.loads(state_path.read_text())
    drift = []
    for item in state.get("owned_files", []):
        path = target_root / item["path"]
        if not path.is_file() or _sha(path.read_bytes()) != item["digest"]:
            drift.append(item["path"])
    return {"ok": not drift, "release_digest": state.get("release_digest"), "drift": drift}


def _healthy(state, root):
    return all((root / item["path"]).is_file()
               and _sha((root / item["path"]).read_bytes()) == item["digest"]
               for item in state.get("owned_files", []))


def _sha(body): return "sha256:" + hashlib.sha256(body).hexdigest()


__all__ = ["apply", "doctor"]

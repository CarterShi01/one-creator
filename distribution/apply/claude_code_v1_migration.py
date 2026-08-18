#!/usr/bin/env python3
"""Recoverably retire files owned by the pre-Distribution Team projector.

The old projector left commands, agents and hooks directly in ``~/.claude``.
They would shadow or duplicate the v2 skills-directory plugin.  A harness stamp
is required before any file is touched; every moved file and the original
settings document remain in a durable backup next to the v2 installation state.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import stat
from datetime import datetime, timezone
from pathlib import Path


COMMANDS = ("ask", "brain", "do", "learn", "next", "ocgoal", "project",
            "result", "team", "work")
HOOK_LIB = ("oc-gate.py", "oc_mcp.py", "oc_project.py", "project_gate.py",
            "runner_bootstrap.py", "selftest_squad_policy.py", "squad-sync.py",
            "squad_gate.py", "squad_policy.py", "squad_runtime.py")
SAFE_NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,80}$")


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    try:
        temp.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
        if path.exists():
            os.chmod(temp, stat.S_IMODE(path.stat().st_mode))
        os.replace(temp, path)
    finally:
        if temp.exists():
            temp.unlink()


def paths(state: Path) -> tuple[Path, Path]:
    return (state.with_name("v1-migration.pending.json"),
            state.with_name("v1-migration.json"))


def _prune_settings(value: dict, config: Path) -> tuple[dict, bool]:
    out = json.loads(json.dumps(value)); changed = False
    hooks = out.get("hooks")
    prefix = str(config / "hooks" / "oc-")
    if isinstance(hooks, dict):
        for event in list(hooks):
            entries = hooks[event]
            if not isinstance(entries, list):
                continue
            kept_entries = []
            for entry in entries:
                if not isinstance(entry, dict) or not isinstance(entry.get("hooks"), list):
                    kept_entries.append(entry)
                    continue
                kept_hooks = []
                for hook in entry["hooks"]:
                    command = hook.get("command") if isinstance(hook, dict) else None
                    # Legacy projector wrote absolute ``.../hooks/oc-*.sh``
                    # commands.  Match that owned prefix only; preserve every
                    # sibling hook and all matcher metadata.
                    if isinstance(command, str) and command.startswith(prefix) and command.endswith(".sh"):
                        changed = True
                    else:
                        kept_hooks.append(hook)
                if kept_hooks:
                    updated = dict(entry); updated["hooks"] = kept_hooks
                    kept_entries.append(updated)
            if kept_entries: hooks[event] = kept_entries
            else: hooks.pop(event, None)
        if not hooks:
            out.pop("hooks", None)
    status = out.get("statusLine")
    if isinstance(status, dict) and status.get("command") == str(config / "oc" / "statusline.sh"):
        out.pop("statusLine", None); changed = True
    return out, changed


def prepare(config: Path, state: Path) -> str:
    config = config.resolve(); state = state.resolve(); pending, committed = paths(state)
    if committed.is_file():
        return "noop"
    if pending.is_file():
        return "prepared"
    stamp_path = config / "oc" / "harness-version"
    if not stamp_path.is_file():
        return "noop"
    stamp = json.loads(stamp_path.read_text())
    agents = tuple(name for name in stamp.get("agents", ())
                   if isinstance(name, str) and SAFE_NAME.fullmatch(name))
    if len(agents) != len(stamp.get("agents", ())):
        raise RuntimeError("unsafe agent name in legacy harness stamp")

    candidates = [*(config / "commands" / f"{name}.md" for name in COMMANDS),
                  *(config / lane / f"{name}.md" for lane in ("agents", "agents-library")
                    for name in agents),
                  *(config / "hooks" / "lib" / name for name in HOOK_LIB),
                  # Retiring only the sources strands their bytecode: the lib
                  # directory then survives every removal as an orphan cache.
                  *(config / "hooks" / "lib" / "__pycache__").glob("*.pyc"),
                  config / "oc" / "harness-version", config / "oc" / "statusline.sh"]
    hooks_dir = config / "hooks"
    if hooks_dir.is_dir():
        candidates.extend(sorted(hooks_dir.glob("oc-*.sh")))
    selected = sorted({path.resolve() for path in candidates if path.is_file()})
    for item in selected:
        if config not in item.parents:
            raise RuntimeError(f"legacy path escapes Claude config: {item}")

    stamp_value = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    backup = state.parent / f"v1-backup-{stamp_value}"
    backup.mkdir(parents=True, exist_ok=False)
    settings = config / "settings.json"
    settings_changed = False
    if settings.is_file():
        document = json.loads(settings.read_text())
        cleaned, settings_changed = _prune_settings(document, config)
        if settings_changed:
            shutil.copy2(settings, backup / "settings.json")
    receipt = {"schema": "oc.claude-code-v1-migration/1", "config_root": str(config),
               "backup": str(backup), "files": [str(path.relative_to(config)) for path in selected],
               "settings_changed": settings_changed, "prepared_at": datetime.now(timezone.utc).isoformat()}
    atomic_json(pending, receipt)
    try:
        for source in selected:
            destination = backup / "files" / source.relative_to(config)
            destination.parent.mkdir(parents=True, exist_ok=True)
            os.replace(source, destination)
        if settings_changed:
            atomic_json(settings, cleaned)
    except Exception:
        rollback(config, state)
        raise
    return "prepared"


def _receipt(config: Path, state: Path) -> tuple[Path, dict]:
    pending, _ = paths(state.resolve())
    if not pending.is_file():
        raise RuntimeError("no pending Claude Code v1 migration")
    receipt = json.loads(pending.read_text())
    if Path(receipt.get("config_root", "")).resolve() != config.resolve():
        raise RuntimeError("Claude Code migration root mismatch")
    backup = Path(receipt["backup"]).resolve()
    if backup.parent != state.resolve().parent or not backup.name.startswith("v1-backup-"):
        raise RuntimeError("unsafe Claude Code migration backup")
    return pending, receipt


def commit(config: Path, state: Path) -> str:
    pending, receipt = _receipt(config, state)
    receipt["status"] = "committed"
    receipt["committed_at"] = datetime.now(timezone.utc).isoformat()
    _, committed = paths(state.resolve())
    atomic_json(committed, receipt); pending.unlink()
    return "migrated"


def rollback(config: Path, state: Path) -> str:
    pending, receipt = _receipt(config, state)
    config = config.resolve(); backup = Path(receipt["backup"]).resolve()
    for rel in receipt.get("files", ()):
        source = backup / "files" / rel
        destination = config / rel
        if source.is_file():
            destination.parent.mkdir(parents=True, exist_ok=True)
            os.replace(source, destination)
    old_settings = backup / "settings.json"
    if receipt.get("settings_changed") and old_settings.is_file():
        os.replace(old_settings, config / "settings.json")
    pending.unlink()
    return "restored"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config-root", required=True)
    parser.add_argument("--state", required=True)
    parser.add_argument("--phase", choices=("prepare", "commit", "rollback"), required=True)
    args = parser.parse_args(); config = Path(args.config_root); state = Path(args.state)
    if args.phase == "prepare": result = prepare(config, state)
    elif args.phase == "commit": result = commit(config, state)
    else: result = rollback(config, state)
    print(result)


if __name__ == "__main__":
    main()

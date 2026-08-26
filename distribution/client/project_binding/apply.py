"""The sole production writer for `.oc/project` and `.oc/project.json`."""

from __future__ import annotations

import base64
import hashlib
import json
import os
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

from distribution.client.project_root import resolve_project_root
from distribution.client.state.layout import ClientLayout, atomic_private_write

from .manifest import BindingManifest, digest, inspect_local_state


class BindingConflictError(RuntimeError):
    pass


def _encoded(value: bytes | None) -> str | None:
    return None if value is None else base64.b64encode(value).decode("ascii")


def _decoded(value: str | None) -> bytes | None:
    return None if value is None else base64.b64decode(value)


def _safe_path(root: Path, relative: str) -> Path:
    path = root
    for part in Path(relative).parts:
        path = path / part
        if path.is_symlink():
            raise PermissionError(f"Project Binding refuses symlink target: {relative}")
    try:
        path.parent.resolve(strict=True).relative_to(root)
    except FileNotFoundError:
        ancestor = path.parent
        while not ancestor.exists():
            ancestor = ancestor.parent
        ancestor.resolve(strict=True).relative_to(root)
    return path


def _replace(path: Path, body: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.oc-binding-{os.getpid()}")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(body)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        directory = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass


def _exclude_body(old: bytes | None) -> bytes:
    text = (old or b"").decode("utf-8", "strict")
    lines = text.splitlines()
    if "/.oc/" not in lines:
        if text and not text.endswith("\n"):
            text += "\n"
        text += "/.oc/\n"
    return text.encode("utf-8")


class ProjectBindingApplier:
    def __init__(self, layout: ClientLayout | None = None,
                 fault: Callable[[str], None] | None = None,
                 machine_ref: str | None = None,
                 target_ids: set[str] | None = None,
                 clock: Callable[[], datetime] | None = None) -> None:
        self.layout = (layout or ClientLayout.resolve()).ensure()
        self.fault = fault or (lambda _stage: None)
        self.machine_ref = machine_ref
        self.target_ids = target_ids
        self.clock = clock or (lambda: datetime.now(timezone.utc))

    def apply(self, manifest_value: dict, *, root: str | Path) -> dict:
        manifest = BindingManifest.validate(manifest_value)
        configured_machine = self.machine_ref or _config_text(self.layout.root / "machine-ref")
        if not configured_machine or configured_machine != manifest.machine_ref:
            raise BindingConflictError("binding ticket belongs to a different Client machine")
        configured_targets = self.target_ids
        if configured_targets is None:
            try:
                configured_targets = set(json.loads((self.layout.root / "targets.json").read_text(encoding="utf-8")))
            except (FileNotFoundError, ValueError):
                configured_targets = set()
        if manifest.target_id not in configured_targets:
            raise BindingConflictError("binding ticket names an uninstalled Client target")
        expires = datetime.fromisoformat(manifest.expires_at.removesuffix("Z") + ("+00:00" if manifest.expires_at.endswith("Z") else ""))
        if self.clock() > expires:
            raise BindingConflictError("binding ticket expired before local apply")
        subject = resolve_project_root(root)
        # An existing ancestor binding may only be refreshed at that canonical root.
        canonical_root = subject.root
        if subject.fingerprint != manifest.root_fingerprint:
            raise BindingConflictError("binding ticket belongs to a different canonical root")
        journal_path = self.layout.binding_transactions / f"{manifest.ticket_id}.json"
        journal = self._journal(journal_path)
        if journal and journal.get("manifest_digest") != manifest.manifest_digest:
            raise BindingConflictError("ticket journal belongs to another manifest")
        if journal and Path(str(journal.get("root") or "")).resolve() != canonical_root:
            raise BindingConflictError("ticket journal belongs to another canonical root")
        if journal is None:
            local = inspect_local_state(subject)
            if local["state_digest"] != manifest.expected_state_digest:
                raise BindingConflictError("local Project binding state changed after review")
            old = {relative: _encoded(_read(_safe_path(canonical_root, relative)))
                   for relative in manifest.allowed_relative_paths}
            desired = {
                ".oc/project.json": manifest.project_cache_body.encode("utf-8"),
                ".oc/project": f"{manifest.project_slug}\n".encode("utf-8"),
            }
            git_exclude = _safe_path(canonical_root, ".git/info/exclude")
            if (canonical_root / ".git").is_dir():
                desired[".git/info/exclude"] = _exclude_body(_read(git_exclude))
            journal = {
                "schema": "oc.project-binding.transaction/1",
                "manifest_digest": manifest.manifest_digest,
                "root": str(canonical_root), "old": old,
                "desired": {name: _encoded(value) for name, value in desired.items()},
                "completed": [],
            }
            atomic_private_write(journal_path, _json(journal))

        desired_bytes = {name: _decoded(value) for name, value in journal["desired"].items()}
        order = [name for name in (".oc/project.json", ".git/info/exclude", ".oc/project")
                 if name in desired_bytes]
        try:
            for relative in order:
                expected = desired_bytes[relative]
                if expected is None:
                    continue
                path = _safe_path(canonical_root, relative)
                if _read(path) != expected:
                    _replace(path, expected)
                if relative not in journal["completed"]:
                    journal["completed"].append(relative)
                    atomic_private_write(journal_path, _json(journal))
                self.fault(relative)
            for relative, expected in desired_bytes.items():
                if _read(_safe_path(canonical_root, relative)) != expected:
                    raise OSError(f"Project Binding read-back failed: {relative}")
        except Exception:
            self._rollback(canonical_root, journal)
            try:
                journal_path.unlink()
            except FileNotFoundError:
                pass
            raise

        files = {relative: hashlib.sha256(value or b"").hexdigest()
                 for relative, value in desired_bytes.items()}
        receipt = {
            "schema": "oc.project-binding.receipt/1", "state": "applied",
            "ticket_id": manifest.ticket_id, "manifest_digest": manifest.manifest_digest,
            "request_digest": manifest.request_digest, "project_ref": manifest.project_ref,
            "project_payload_digest": manifest.project_payload_digest,
            "root_fingerprint": manifest.root_fingerprint,
            "machine_ref": manifest.machine_ref, "target_id": manifest.target_id,
            "expected_state_digest": manifest.expected_state_digest, "files": files,
            "receipt_digest": "",
        }
        receipt["receipt_digest"] = digest({key: value for key, value in receipt.items()
                                             if key != "receipt_digest"})
        try:
            journal_path.unlink()
        except FileNotFoundError:
            pass
        return receipt

    @staticmethod
    def _journal(path: Path) -> dict | None:
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None

    @staticmethod
    def _rollback(root: Path, journal: dict) -> None:
        for relative in reversed(journal.get("completed") or []):
            path = _safe_path(root, relative)
            old = _decoded(journal["old"].get(relative))
            if old is None:
                try:
                    path.unlink()
                except FileNotFoundError:
                    pass
            else:
                _replace(path, old)


def _read(path: Path) -> bytes | None:
    try:
        return path.read_bytes() if path.is_file() else None
    except OSError as error:
        raise PermissionError(f"cannot read Project Binding target: {path.name}") from error


def _json(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True,
                       separators=(",", ":")) + "\n").encode()


def _config_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return ""


__all__ = ["BindingConflictError", "ProjectBindingApplier"]

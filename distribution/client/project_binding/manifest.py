"""Client-side validation of the Project Binding wire contract."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from dataclasses import asdict, dataclass

from distribution.client.project_root import ProjectRoot, resolve_project_root


ALLOWED_RELATIVE_PATHS = (".oc/project.json", ".git/info/exclude", ".oc/project")


def digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class BindingManifest:
    schema_version: str
    operation: str
    ticket_id: str
    request_digest: str
    workflow_ref: str | None
    project_ref: str
    project_slug: str
    project_revision: int
    project_payload: dict
    project_payload_digest: str
    project_cache_body: str
    root_fingerprint: str
    machine_ref: str
    target_id: str
    allowed_relative_paths: list[str]
    expected_state_digest: str
    principal_ref: str
    expires_at: str
    manifest_digest: str

    @classmethod
    def validate(cls, value: dict) -> "BindingManifest":
        fields = set(cls.__dataclass_fields__)
        if set(value) != fields:
            raise ValueError(f"Project Binding manifest fields differ: {sorted(set(value) ^ fields)}")
        manifest = cls(**value)
        if manifest.schema_version != "oc.project-binding.manifest/1":
            raise ValueError("unsupported Project Binding manifest version")
        if manifest.operation not in {"create", "bind"}:
            raise ValueError("unsupported Project Binding operation")
        unsigned = asdict(manifest)
        unsigned.pop("manifest_digest")
        if digest(unsigned) != manifest.manifest_digest:
            raise ValueError("Project Binding manifest digest mismatch")
        if digest(manifest.project_payload) != manifest.project_payload_digest:
            raise ValueError("Project payload digest mismatch")
        if tuple(manifest.allowed_relative_paths) != ALLOWED_RELATIVE_PATHS:
            raise ValueError("Project Binding path allowlist is not recognized by this Client")
        if manifest.project_ref != f"project://{manifest.project_slug}":
            raise ValueError("Project ref and slug disagree")
        return manifest


def _safe_existing(root: Path, relative: str) -> Path:
    current = root
    for part in Path(relative).parts:
        current = current / part
        if current.is_symlink():
            raise PermissionError(f"Project Binding refuses symlink target: {relative}")
    return current


def _bytes(root: Path, relative: str) -> bytes | None:
    path = _safe_existing(root, relative)
    try:
        return path.read_bytes() if path.is_file() else None
    except OSError as error:
        raise PermissionError(f"cannot inspect Project Binding target: {relative}") from error


def inspect_local_state(root: str | Path | ProjectRoot) -> dict:
    subject = root if isinstance(root, ProjectRoot) else resolve_project_root(root)
    files = {}
    for relative in ALLOWED_RELATIVE_PATHS:
        value = _bytes(subject.root, relative)
        files[relative] = None if value is None else hashlib.sha256(value).hexdigest()
    return {
        "schema": "oc.project-binding.local-state/1",
        "root": str(subject.root),
        "root_fingerprint": subject.fingerprint,
        "project": subject.slug,
        "anchor_state": subject.anchor_state,
        "files": files,
        "state_digest": digest(files),
    }


__all__ = ["ALLOWED_RELATIVE_PATHS", "BindingManifest", "digest", "inspect_local_state"]

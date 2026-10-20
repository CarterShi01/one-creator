"""OC's adjustable Task-to-Project knowledge promotion rules."""

from __future__ import annotations

import hashlib
import json
import re


KNOWLEDGE_PROMOTION_POLICY = {
    "policy_id": "oc.project.knowledge-promotion",
    "version": 1,
    "approval": "founder-required",
}

_SAFE_PATH = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]*\.md$")


def _task_context_prefix(project: str, task_id: str) -> str:
    return f"project://{project}/work/tasks/{task_id}/context/"


def validate_source_refs(project: str, task_id: str, source_refs: list[str]) -> tuple[str, ...]:
    prefix = _task_context_prefix(project, task_id)
    legacy = f"memory://project/{project}/tasks/{task_id}/context/"
    normalized = tuple(dict.fromkeys(
        prefix + value[len(legacy):] if value.startswith(legacy) else value
        for value in (str(item or "").strip() for item in source_refs)
    ))
    if not normalized or any(not value.startswith(prefix) for value in normalized):
        raise ValueError("knowledge promotion sources must belong to the selected Task Context")
    if not any(value == prefix + "findings.md" for value in normalized):
        raise ValueError("knowledge promotion must cite the Task findings.md")
    return normalized


def promotion_decision(*, project: str, task_id: str, genre: str, path: str,
                       source_refs: list[str], target: dict) -> dict:
    selected_path = str(path or "").strip("/")
    if not _SAFE_PATH.fullmatch(selected_path) or ".." in selected_path.split("/"):
        raise ValueError("knowledge promotion path must be a safe relative Markdown path")
    sources = validate_source_refs(project, task_id, source_refs)
    location = str(target.get("location") or "")
    if location not in {"project-resource", "project-git"}:
        raise ValueError("knowledge promotion has no writable Project document target")
    if location == "project-git" and target.get("available") is not True:
        raise RuntimeError("Project Git knowledge target has no confirmed workspace")
    return {
        **KNOWLEDGE_PROMOTION_POLICY,
        "allowed": True,
        "source_refs": list(sources),
        "genre": genre,
        "path": selected_path,
        "target_location": location,
    }


def provenance_body(*, body: str, promotion_id: str, task_ref: str,
                    source_refs: tuple[str, ...]) -> str:
    text = str(body or "").strip()
    if not text:
        raise ValueError("knowledge promotion draft must not be empty")
    sources = "\n".join(f"- {value}" for value in source_refs)
    return (
        f"{text}\n\n---\n\n"
        f"## OC provenance\n\n"
        f"Promotion: project-knowledge://{promotion_id}\n\n"
        f"Task: {task_ref}\n\n"
        f"Sources:\n{sources}\n"
    )


def application_manifest(*, promotion_id: str, project: str, target: dict,
                         content: str, source_refs: tuple[str, ...]) -> dict:
    document_digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
    unsigned = {
        "schema_version": "oc.project-knowledge-application/1",
        "promotion_id": promotion_id,
        "project_ref": f"project://{project}",
        "target_ref": str(target.get("ref") or ""),
        "relative_path": str(target.get("relative_path") or ""),
        "workspace_ref": target.get("workspace_ref"),
        "machine_ref": target.get("machine_ref"),
        "workspace": target.get("workspace"),
        "document_digest": document_digest,
        "source_refs": list(source_refs),
    }
    return {
        **unsigned,
        "manifest_digest": hashlib.sha256(json.dumps(
            unsigned, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        ).encode()).hexdigest(),
    }


__all__ = [
    "KNOWLEDGE_PROMOTION_POLICY", "application_manifest", "promotion_decision",
    "provenance_body", "validate_source_refs",
]

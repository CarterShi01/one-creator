"""OC's adjustable Task-to-Project knowledge promotion rules."""

from __future__ import annotations

import re

from oc_app.kernel.references import task_context_ref


KNOWLEDGE_PROMOTION_POLICY = {
    "policy_id": "oc.project.knowledge-promotion",
    "version": 1,
    "approval": "founder-required",
}

DOCUMENT_GENRES = ("product", "design", "adr", "research", "runbook", "reference")

_SAFE_PATH = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]*\.md$")


def validate_source_refs(task_id: str, source_refs: list[str]) -> tuple[str, ...]:
    prefix = task_context_ref(task_id) + "/"
    normalized = tuple(dict.fromkeys(str(item or "").strip() for item in source_refs))
    if not normalized or any(not value.startswith(prefix) for value in normalized):
        raise ValueError("knowledge promotion sources must belong to the selected Task Context")
    if not any(value == prefix + "findings.md" for value in normalized):
        raise ValueError("knowledge promotion must cite the Task findings.md")
    return normalized


def promotion_target(*, project: str, genre: str, path: str) -> dict:
    """Where an approved promotion is written: always the Project's own documents.

    The fixed rule is ``project://<slug>/context/<genre>/<path>``, stored at
    ``projects/<slug>/documents/<genre>/<path>`` in the Project Resource tree.
    """

    if genre not in DOCUMENT_GENRES:
        raise ValueError(f"unknown Project document genre: {genre}")
    selected_path = str(path or "").strip("/")
    return {
        "ref": f"project://{project}/context/{genre}/{selected_path}",
        "genre": genre, "location": "project-resource",
        "relative_path": f"documents/{genre}/{selected_path}",
    }


def promotion_decision(*, task_id: str, genre: str, path: str,
                       source_refs: list[str]) -> dict:
    selected_path = str(path or "").strip("/")
    if not _SAFE_PATH.fullmatch(selected_path) or ".." in selected_path.split("/"):
        raise ValueError("knowledge promotion path must be a safe relative Markdown path")
    sources = validate_source_refs(task_id, source_refs)
    return {
        **KNOWLEDGE_PROMOTION_POLICY,
        "allowed": True,
        "source_refs": list(sources),
        "genre": genre,
        "path": selected_path,
        "target_location": "project-resource",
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


__all__ = [
    "DOCUMENT_GENRES", "KNOWLEDGE_PROMOTION_POLICY", "promotion_decision",
    "promotion_target", "provenance_body", "validate_source_refs",
]

"""Narrow Task execution and result tools over the Work Module API."""

from __future__ import annotations

from contexture import Tool

from oc_app.capabilities.access import services


class ListTaskContext(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="list-context",
            description="List one Task Context without loading document bodies.",
            read_only=True,
        )

    async def invoke(self, subject_ref: str, path: str = "", limit: int = 200) -> dict:
        return services(self).work_api.list_context(subject_ref, path=path, limit=limit)


class ReadTaskContext(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="read-context",
            description="Read one selected Task Context document.",
            read_only=True,
        )

    async def invoke(
        self, subject_ref: str, ref: str, byte_budget: int = 262_144,
    ) -> dict:
        return services(self).work_api.read_context(
            subject_ref, ref=ref, byte_budget=byte_budget,
        )


class AppendTaskNotes(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="append-notes",
            description="Append resumable execution state to this Task's notes.md.",
        )

    async def invoke(
        self, subject_ref: str, body: str, title: str | None = None,
        expected_etag: str | None = None,
    ) -> dict:
        return services(self).work_api.append_context(
            subject_ref, destination="notes.md", body=body, title=title,
            expected_etag=expected_etag,
        )


def _result_document(value: str) -> str:
    document = str(value or "").strip()
    if document not in {"findings.md", "acceptance.md"}:
        raise ValueError("document must be findings.md or acceptance.md")
    return document


class WriteTaskResult(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="write-result",
            description="Create or replace findings.md or acceptance.md under optional etag CAS.",
        )

    async def invoke(
        self, subject_ref: str, document: str, body: str,
        expected_etag: str | None = None,
    ) -> dict:
        return services(self).work_api.write_context(
            subject_ref, ref=_result_document(document), body=body,
            expected_etag=expected_etag,
        )


class AppendTaskResult(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="append-result",
            description="Append a durable entry to findings.md or acceptance.md.",
        )

    async def invoke(
        self, subject_ref: str, document: str, body: str,
        title: str | None = None, expected_etag: str | None = None,
    ) -> dict:
        return services(self).work_api.append_context(
            subject_ref, destination=_result_document(document), body=body,
            title=title, expected_etag=expected_etag,
        )


__all__ = [
    "AppendTaskNotes", "AppendTaskResult", "ListTaskContext", "ReadTaskContext",
    "WriteTaskResult",
]

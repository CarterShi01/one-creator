"""An Agent's own self-description page: written by that Agent, read by its person.

The page lives in the space folder at ``agents/<agent_key>/self.md`` (below the
shared content root, the space's ``agents/`` area), next to Project content, so
the person opens it in 系统 › 文件 like any file and sees its versions in the
space history. Only the Agent connection the page belongs to writes it; the
identity comes from the calling credential, never from an argument.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from oc_app.platform.change_emission import emit_change
from oc_app.platform.resource_changes import ChangePublisher

from ..domain import (
    agent_key, parse_self_description, render_self_description, self_description_path,
)
from .redaction import redact_sensitive_text

_AGENT_CREDENTIALS = frozenset({"hand", "oauth_mcp"})
_PAGE_BYTES = 64 * 1024


class SelfDescriptionConflictError(RuntimeError):
    """The page changed since the etag the writer read."""


def _modified(value: object) -> str | None:
    if not isinstance(value, int):
        return None
    moment = datetime.fromtimestamp(value / 1_000_000_000, tz=timezone.utc)
    return moment.isoformat(timespec="seconds").replace("+00:00", "Z")


def _etag(value: object) -> str | None:
    return None if value is None else str(value).removeprefix("sha256:")


@dataclass(slots=True)
class AgentSelfDescriptionApplication:
    #: The shared root content Store; the page is written below ``content/``.
    store: Any
    #: Facts of the calling credential: ``client_id``, ``label``, ``kind``.
    credential: Callable[[], dict]
    clock: Callable[[], str]
    changes: ChangePublisher | None = None
    #: The space's file history (``keep`` / ``keep_file`` / ``record``): every
    #: version of a page is kept and listed like any space file.
    history: Any = None

    def _files(self):
        return self.store.scope("content")

    def _caller_agent(self) -> dict | None:
        facts = dict(self.credential() or {})
        if str(facts.get("kind") or "") not in _AGENT_CREDENTIALS or not facts.get("client_id"):
            return None
        return facts

    def write(self, *, skills: str, connections: str, expected_etag: str = "") -> dict:
        """Replace the calling Agent's own page with its two reported parts."""
        agent = self._caller_agent()
        if agent is None:
            raise PermissionError("only a connected Agent writes its own self-description")
        client_id = str(agent["client_id"])
        path = self_description_path(client_id)
        body = render_self_description(
            label=str(agent.get("label") or client_id),
            skills=redact_sensitive_text(str(skills or "")),
            connections=redact_sensitive_text(str(connections or "")),
            at=self.clock(),
        ).encode("utf-8")
        files = self._files()
        current = None
        try:
            current = files.stat(path, hash_content=True)
        except FileNotFoundError:
            pass
        expected = str(expected_etag or "").strip()
        if expected and (current is None or _etag(current.get("etag")) != expected.removeprefix("sha256:")):
            raise SelfDescriptionConflictError("the self-description changed; read it again")
        before = (self.history.keep_file(files, path)
                  if self.history is not None and current is not None else None)
        try:
            files.write(path, body,
                        expected_etag=current.get("etag") if current is not None else None,
                        create_only=current is None, max_bytes=_PAGE_BYTES)
        except Exception as error:
            if type(error).__name__ in {"FileConflict", "FileExistsError"}:
                raise SelfDescriptionConflictError("the self-description changed; read it again") from error
            raise
        if self.history is not None:
            self.history.record(actor=str(agent.get("label") or client_id), op="write", path=path,
                                size=len(body), before=before, after=self.history.keep(body))
        key = agent_key(client_id)
        emit_change(self.changes, "agent", f"agent://{key}", scope={
            "read_path": "/v1/agent/self", "query": {"client_id": client_id},
            "aggregate": True, "event": "self-description",
        })
        return {"ok": True, **self._view(client_id)}

    def read(self, client_id: str = "") -> dict:
        """One Agent connection's page; an Agent without an argument reads its own."""
        client = str(client_id or "").strip()
        if not client:
            agent = self._caller_agent()
            if agent is None:
                raise ValueError("client_id is required")
            client = str(agent["client_id"])
        return self._view(client)

    def _view(self, client_id: str) -> dict:
        path = self_description_path(client_id)
        view = {"schema_version": "oc.agent-self-description/1", "client_id": client_id,
                "agent_key": agent_key(client_id), "path": path, "exists": False,
                "text": "", "skills": "", "connections": "", "etag": None,
                "modified_at": None}
        try:
            row = self._files().read(path, byte_budget=_PAGE_BYTES)
        except FileNotFoundError:
            return view
        text = bytes(row["data"]).decode("utf-8", errors="replace")
        return {**view, "exists": True, "text": text, **parse_self_description(text),
                "etag": _etag(row.get("etag")), "modified_at": _modified(row.get("mtime_ns"))}


__all__ = ["AgentSelfDescriptionApplication", "SelfDescriptionConflictError"]

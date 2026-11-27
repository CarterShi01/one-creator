"""Versioned, authorized references selected for one Task; never a body store."""

from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass
import re
from urllib.parse import unquote, urlsplit
from ..domain.errors import WorkConflictError


DEFAULT_INPUT_BYTES = 262_144
MAX_INPUT_BYTES = 1_048_576
MAX_INPUTS = 32
_ETAG = re.compile(r"^(?:sha256:)?[a-f0-9]{64}$")

class InputSourceFailure(RuntimeError):
    def __init__(self, reason: str) -> None:
        if reason not in {"source_changed", "source_version_unavailable", "source_unavailable"}:
            raise ValueError("unknown input source failure")
        self.reason = reason
        super().__init__(reason)


def input_budget(value: object) -> int:
    if type(value) is not int or not 0 <= value <= MAX_INPUT_BYTES:
        raise ValueError(f"byte_budget must be an integer between 0 and {MAX_INPUT_BYTES}")
    return value


def source_kind(ref: object) -> str:
    if not isinstance(ref, str) or not ref or len(ref) > 2048:
        raise ValueError("input ref must be a non-empty stable reference")
    if ref.startswith(("team/", "contexture://", "ctxg:v1:")):
        if any(part in {"", ".", ".."} for part in ref.removeprefix("team/").split("/")):
            raise ValueError("invalid method ref")
        return "method"
    parsed = urlsplit(ref)
    if parsed.scheme not in {"project", "work"} or parsed.query or parsed.fragment:
        raise ValueError("inputs require Project, Task Context or Team method references")
    parts = unquote(parsed.path).strip("/").split("/")
    if (not parsed.netloc or any(part in {"", ".", ".."} or part.startswith(".")
                                 or "\\" in part or "\x00" in part for part in parts)):
        raise ValueError("invalid input resource path")
    if parsed.scheme == "project" and parts[0] == "context" and len(parts) > 1:
        return "document"
    if (parsed.scheme == "work" and parsed.netloc == "task" and len(parts) > 2
            and parts[0].isdigit() and int(parts[0]) > 0 and parts[1] == "context"):
        return "document"
    raise ValueError("input ref must name a document or method, not a collection")


def normalize_bindings(value: object) -> list[dict]:
    if not isinstance(value, list) or len(value) > MAX_INPUTS:
        raise ValueError(f"bindings must be a list of at most {MAX_INPUTS} sources")
    rows, seen = [], set()
    for raw in value:
        if not isinstance(raw, dict) or set(raw) - {"ref", "version", "required", "usage"}:
            raise ValueError("an input binding requires ref, version, required and usage only")
        ref = raw.get("ref")
        kind = source_kind(ref)
        if ref in seen:
            raise ValueError("input bindings must have unique references")
        seen.add(ref)
        required = raw.get("required", True)
        usage = raw.get("usage", "")
        if type(required) is not bool or not isinstance(usage, str) or len(usage) > 500:
            raise ValueError("input required must be boolean and usage at most 500 characters")
        version = raw.get("version")
        if version is not None:
            if not isinstance(version, dict):
                raise ValueError("input version must be an object")
            if kind == "document":
                if set(version) != {"etag"} or not isinstance(version["etag"], str) or not _ETAG.fullmatch(version["etag"]):
                    raise ValueError("document version requires a SHA-256 etag")
            elif set(version) != {"graph_version"} or not isinstance(version["graph_version"], dict):
                raise ValueError("method version requires graph_version")
        rows.append({"ref": ref, "version": deepcopy(version), "required": required, "usage": usage.strip()})
    return rows


def read_version(value: dict, kind: str) -> dict:
    if kind == "method":
        version = value.get("graph_version")
        if not isinstance(version, dict) or not version:
            raise RuntimeError("method_version_unavailable")
        return {"graph_version": deepcopy(version)}
    etag = value.get("etag")
    if not isinstance(etag, str) or not _ETAG.fullmatch(etag):
        raise RuntimeError("source_version_unavailable")
    return {"etag": etag}


@dataclass(slots=True)
class WorkInputs:
    reader: Callable[[dict, int], dict] | None

    def _read(self, binding: dict, budget: int) -> dict:
        if self.reader is None:
            raise RuntimeError("Work input reader is unavailable")
        return self.reader(binding, budget)

    def pin(self, bindings: object) -> list[dict]:
        rows = normalize_bindings(bindings)
        for row in rows:
            selected = self._read(row, 0)
            actual = read_version(selected, source_kind(row["ref"]))
            if row["version"] is not None and actual != row["version"]:
                raise WorkConflictError("source_changed: " + row["ref"])
            row["version"] = actual
        return rows

    def read(self, task_ref: str, bindings: object, *, byte_budget: int) -> dict:
        limit = input_budget(byte_budget)
        remaining = limit
        documents, methods, omissions = [], [], []
        rows = normalize_bindings(bindings)
        for binding in sorted(rows, key=lambda row: not row["required"]):
            kind = source_kind(binding["ref"])
            if binding["version"] is None:
                raise ValueError("stored input binding has no pinned version")
            try:
                selected = self._read(binding, remaining)
                version = read_version(selected, kind)
                if version != binding["version"]:
                    reason = "source_changed"
                elif selected.get("encoding") == "base64":
                    reason = "source_not_text"
                else:
                    reason = ""
            except PermissionError:
                reason = "source_unavailable"
            except (FileNotFoundError, KeyError):
                reason = "source_version_unavailable"
            except InputSourceFailure as error:
                reason = error.reason
            except RuntimeError as error:
                reason = "source_version_unavailable" if "version" in str(error) else "source_unavailable"
            if reason:
                omissions.append({"ref": binding["ref"], "reason": reason, "required": binding["required"]})
                continue
            content = selected.get("content")
            if not isinstance(content, str):
                raise RuntimeError("input owner returned no text content")
            encoded = content.encode("utf-8")
            truncated = bool(selected.get("truncated")) or len(encoded) > remaining
            if len(encoded) > remaining:
                content = encoded[:remaining].decode("utf-8", errors="ignore")
            size = len(content.encode("utf-8"))
            remaining -= size
            row = {
                "ref": binding["ref"], "version": version, "usage": binding["usage"],
                "required": binding["required"], "content": content, "bytes": size,
                "truncated": truncated,
            }
            (methods if kind == "method" else documents).append(row)
            if truncated:
                omissions.append({"ref": binding["ref"], "reason": "budget_exceeded", "required": binding["required"]})
        return {
            "schema": "oc.work-inputs/1", "task_ref": task_ref,
            "complete": not any(row["required"] for row in omissions),
            "documents": documents, "methods": methods, "omissions": omissions,
            "budget": {"limit_bytes": limit, "content_bytes": limit - remaining, "remaining_bytes": remaining},
        }

"""Scoped body reader for Context carriers (Memory, runlog, Artifact, repo files).

The set of **legal ref schemes is not hardcoded here** — it comes from the Context
carrier registry (`context/core/carriers.yaml`, ADR 0080 ②). Adding a carrier is a
data change plus a handler; it is never an `elif` in this file.

Fail-closed twice over: a scheme the registry does not declare, a scheme the registry
declares but this reader has no handler for (e.g. `status: planned`), and an object the
caller may not see all return the **same** `not_found` shape — absence and denial must
be indistinguishable (ADR 0078).
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from urllib.parse import urlparse

import _repo
import memory_tools as memory
import projects_registry as projects
import task_runtime
from task_store import EXTENSION_URI


MAX_REFS = 8
MAX_BUDGET = 24_000
DEFAULT_BUDGET = 12_000
_SLUG = re.compile(r"^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$")
_ARTIFACT_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._~-]{0,159}$")
_ENTRY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._~/-]{0,239}$")


class ContextReadError(ValueError):
    pass


def registry_schemes():
    """Legal ref schemes, from the Context carrier registry (single source of truth).

    A broken/absent registry is a **deployment fault, not a missing object**, so it
    raises loudly instead of degrading into a silent empty whitelist (which would make
    every ref look like `not_found`).
    """
    try:
        return set(_repo.context_api().read_schemes())
    except Exception as exc:  # noqa: BLE001
        raise ContextReadError(
            "context carrier registry unavailable: %s: %s" % (type(exc).__name__, exc)) from exc


def _trim(text, budget):
    raw = str(text or "").encode("utf-8")
    if len(raw) <= budget:
        return raw.decode("utf-8"), False, len(raw)
    value = raw[:budget].decode("utf-8", "ignore")
    return value, True, len(value.encode("utf-8"))


def _project_slug(ref):
    value = str(ref or "")
    return value[len("project://"):] if value.startswith("project://") else value


def _safe_file(root, relative):
    base = Path(root).resolve()
    candidate = (base / relative).resolve()
    try:
        candidate.relative_to(base)
    except ValueError as exc:
        raise ContextReadError("not_found") from exc
    return candidate


class ContextReader:
    def __init__(self, principal, role, *, runtime=None, declarations=None,
                 runlog_root=None, repo_root=None, carrier_schemes=None):
        self.principal = str(principal or "").strip().lower()
        self.role = str(role or "").strip().lower()
        self.runtime = runtime
        self.declarations = declarations if declarations is not None else projects.declarations()
        home = os.environ.get("HERMES_HOME") or "~/workspace/one-creator/hermes-home"
        self.runlog_root = os.path.abspath(os.path.expanduser(
            runlog_root or os.environ.get("OC_RUNLOG_ROOT") or os.path.join(home, "memories", "runlogs")))
        self.repo_root = os.path.abspath(repo_root or _repo.REPO)
        # Injectable only so selftests can prove fail-closed behaviour; production passes None.
        self._carrier_schemes = None if carrier_schemes is None else set(carrier_schemes)

    def carrier_schemes(self):
        if self._carrier_schemes is None:
            self._carrier_schemes = registry_schemes()
        return self._carrier_schemes

    def _runtime(self):
        if self.runtime is None:
            self.runtime = task_runtime.TaskRuntime.from_identity(self.principal, self.role)
        return self.runtime

    def _visible_projects(self, audience, allowed_project_refs):
        requested = {_project_slug(value) for value in (allowed_project_refs or [])}
        requested.discard("")
        if audience == "partner":
            public = {slug for slug, record in self.declarations.items()
                      if record.get("exposure") == "public"}
            return public & requested
        runtime = self._runtime()
        scoped = {_project_slug(value) for value in runtime.scope.visible_project_refs}
        if requested:
            scoped &= requested
        return scoped

    @staticmethod
    def _not_found(ref):
        return {"ref": ref, "error": "not_found"}

    def _memory(self, ref, parsed, visible, budget, audience):
        segments = [part for part in parsed.path.split("/") if part]
        host = parsed.netloc
        if host == "global":
            if audience != "founder" or self.role != "cockpit":
                return self._not_found(ref)
            name = segments[0] if segments else "MEMORY.md"
            if name not in {"MEMORY.md", "USER.md", "global-notes.md"}:
                return self._not_found(ref)
            result = memory.read(scope="global")
            content = (result.get("global") or {}).get(name)
            if content is None:
                return self._not_found(ref)
            text, truncated, used = _trim(content, budget)
            return {"ref": ref, "content_type": "text/markdown", "content": text,
                    "truncated": truncated, "bytes": used}
        slug = segments[0] if host == "project" and segments else host
        if not _SLUG.fullmatch(slug or "") or slug not in visible:
            return self._not_found(ref)
        result = memory.read(scope="project", slug=slug)
        project = result.get("project") or {}
        if not project.get("exists"):
            return self._not_found(ref)
        text, truncated, used = _trim(project.get("content") or "", budget)
        return {"ref": ref, "project_ref": "project://%s" % slug,
                "content_type": "text/markdown", "content": text,
                "truncated": truncated, "bytes": used}

    def _runlog(self, ref, parsed, visible, budget):
        slug = parsed.netloc
        entry = parsed.path.lstrip("/")
        if (not _SLUG.fullmatch(slug or "") or slug not in visible
                or not _ENTRY.fullmatch(entry or "") or ".." in entry.split("/")):
            return self._not_found(ref)
        candidates = [entry] if Path(entry).suffix else [entry + ".md", entry + ".jsonl"]
        for relative in candidates:
            path = _safe_file(os.path.join(self.runlog_root, slug), relative)
            if path.is_file():
                try:
                    content = path.read_text(encoding="utf-8")
                except OSError:
                    return self._not_found(ref)
                text, truncated, used = _trim(content, budget)
                kind = "application/x-ndjson" if path.suffix == ".jsonl" else "text/markdown"
                return {"ref": ref, "project_ref": "project://%s" % slug,
                        "content_type": kind, "content": text,
                        "truncated": truncated, "bytes": used}
        return self._not_found(ref)

    def _repo_part(self, url, visible, budget):
        parsed = urlparse(url)
        slug = parsed.netloc
        relative = parsed.path.lstrip("/")
        if not _SLUG.fullmatch(slug or "") or slug not in visible or not relative:
            return None
        if slug == "one-creator":
            root = self.repo_root
        else:
            record = projects.read(slug) or {}
            root = record.get("local_workdir")
        if not root:
            return None
        try:
            path = _safe_file(root, relative)
        except ContextReadError:
            return None
        if not path.is_file():
            return None
        try:
            content = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            return None
        text, truncated, used = _trim(content, budget)
        return {"content_type": "text/plain", "content": text,
                "truncated": truncated, "bytes": used}

    def _repo_ref(self, ref, parsed, visible, budget, audience):
        """Top-level `repo://<project-slug>/<path>` — the `records` carrier's read path.

        Same resolver (and therefore the same visibility + traversal guards) that an
        Artifact part already used; ADR 0080 promotes it to a first-class ref so work
        docs are reachable without wrapping them in an Artifact first.
        """
        resolved = self._repo_part(ref, visible, budget)
        if resolved is None:
            return self._not_found(ref)
        return {"ref": ref, "project_ref": "project://%s" % parsed.netloc,
                "content_type": resolved["content_type"], "content": resolved["content"],
                "truncated": resolved["truncated"], "bytes": resolved["bytes"]}

    def _artifact(self, ref, parsed, visible, budget, audience):
        task_id = parsed.netloc
        artifact_id = parsed.path.lstrip("/")
        if not _ARTIFACT_ID.fullmatch(task_id or "") or not _ARTIFACT_ID.fullmatch(artifact_id or ""):
            return self._not_found(ref)
        try:
            task = self._runtime().get(task_id, include_artifacts=True)
        except Exception:  # authority intentionally hides absence vs denial
            return self._not_found(ref)
        extension = (task.get("metadata") or {}).get(EXTENSION_URI) or {}
        project_ref = extension.get("projectRef")
        slug = _project_slug(project_ref)
        if slug not in visible:
            return self._not_found(ref)
        artifact = next((item for item in task.get("artifacts") or []
                         if item.get("artifactId") == artifact_id), None)
        if artifact is None:
            return self._not_found(ref)
        chunks = []
        unresolved_count = 0
        used = 0
        truncated = False
        for part in artifact.get("parts") or []:
            remaining = budget - used
            if remaining <= 0:
                truncated = True
                break
            content = None
            content_type = "text/plain"
            if isinstance(part.get("text"), str):
                content = part["text"]
            elif "raw" in part or "data" in part:
                content = json.dumps(part.get("raw", part.get("data")), ensure_ascii=False)
                content_type = "application/json"
            elif isinstance(part.get("url"), str):
                url = part["url"]
                scheme = urlparse(url).scheme
                if scheme == "repo":
                    resolved = self._repo_part(url, visible, remaining)
                    if resolved:
                        content = resolved["content"]
                        content_type = resolved["content_type"]
                elif scheme == "memory":
                    resolved = self._memory(url, urlparse(url), visible, remaining, audience)
                    if not resolved.get("error"):
                        content = resolved["content"]
                        content_type = resolved["content_type"]
                if content is None:
                    unresolved_count += 1
            if content is not None:
                text, cut, size = _trim(content, remaining)
                chunks.append({"content_type": content_type, "content": text})
                used += size
                truncated = truncated or cut
        return {"ref": ref, "project_ref": project_ref, "content_type": "application/a2a-artifact+json",
                "name": artifact.get("name"), "description": artifact.get("description"),
            "parts": chunks, "unresolved_ref_count": unresolved_count,
                "truncated": truncated, "bytes": used}

    def read(self, refs, *, audience="founder", allowed_project_refs=None,
             byte_budget=DEFAULT_BUDGET):
        if audience not in {"founder", "partner"}:
            raise ContextReadError("audience must be founder or partner")
        if not isinstance(refs, (list, tuple)) or not refs or len(refs) > MAX_REFS:
            raise ContextReadError("refs must contain 1-%d semantic refs" % MAX_REFS)
        if type(byte_budget) is not int or byte_budget < 1 or byte_budget > MAX_BUDGET:
            raise ContextReadError("byte_budget must be 1-%d" % MAX_BUDGET)
        visible = self._visible_projects(audience, allowed_project_refs)
        schemes = self.carrier_schemes()
        handlers = {
            "memory": self._memory,
            "runlog": lambda ref, parsed, vis, budget, aud: self._runlog(ref, parsed, vis, budget),
            "artifact": self._artifact,
            "repo": self._repo_ref,
        }
        items = []
        remaining = byte_budget
        for value in refs:
            ref = str(value or "").strip()
            parsed = urlparse(ref)
            # Two gates, one outcome: the registry must declare the scheme AND this reader
            # must implement it. A declared-but-unimplemented carrier (status: planned)
            # therefore looks exactly like a missing object, never like a crash.
            handler = handlers.get(parsed.scheme) if parsed.scheme in schemes else None
            item = handler(ref, parsed, visible, remaining, audience) if handler else self._not_found(ref)
            items.append(item)
            remaining -= int(item.get("bytes") or 0)
        return {"ok": True, "items": items, "byte_budget": byte_budget,
                "bytes": byte_budget - remaining, "truncated": remaining <= 0}

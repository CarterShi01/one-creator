"""Scoped body reader for Context carriers (Memory, runlog, Artifact, repo files).

The set of legal ref schemes is not hardcoded here -- it comes from the Context derived view
(`context/api.py`). Adding an entry is a declaration change plus a handler; it is never an `elif` in
this file.

Fail-closed twice over: a scheme the derived view does not declare, a scheme it declares but this
reader has no handler for (e.g. `status: planned`), and an object the caller may not see all return
the same `not_found` shape -- absence and denial must be indistinguishable.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

import yaml

import _repo
from context_ref_resolver import ContextRefResolver, parse_any
import memory_space
import memory_tools as memory
import projects_registry as projects
import desk_resources as desk_surface
from kernel import storage_port
from workitem_object_store import WorkItemObjectStore


MAX_REFS = 8
MAX_BUDGET = 24_000
DEFAULT_BUDGET = 12_000
_SLUG = re.compile(r"^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$")
_ARTIFACT_ID = re.compile(r"^[a-z0-9](?:[a-z0-9._-]{0,126}[a-z0-9])?$")
_ENTRY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._~/-]{0,239}$")


def _workitem_id_re():
    """The WorkItem id regex -- the single source of truth lives in `workitem/api.py`, forwarded through
    context/api.py.

    This used to keep its own byte-for-byte copy of the upstream pattern (one of three ref-syntax
    authorities scattered across the repo), and the two copies could drift with nothing to notice.
    It now falls back to an equivalent copy only when the upstream value is unavailable, and
    `context_api.validation_errors()`'s rule 8 guards against the two ever drifting apart.
    """
    try:
        return _repo.context_api().workitem_id_pattern()
    except Exception:  # noqa: BLE001 -- the read gate must never crash just because the declaration side is unavailable
        return re.compile(r"^wi_[a-z0-9](?:[a-z0-9._-]{0,126}[a-z0-9])?$")


class ContextReadError(ValueError):
    pass


def registry_schemes():
    """Legal ref schemes, from the Context carrier declarations (single source of truth).

    A broken/absent declaration view is a **deployment fault, not a missing object**, so it
    raises loudly instead of degrading into a silent empty whitelist (which would make
    every ref look like `not_found`).
    """
    try:
        return set(_repo.context_api().read_schemes())
    except Exception as exc:  # noqa: BLE001
        raise ContextReadError(
            "context carrier declarations unavailable: %s: %s" % (type(exc).__name__, exc)) from exc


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
    def __init__(self, principal, role, *, workitems=None, declarations=None,
                 runlog_root=None, repo_root=None, carrier_schemes=None, desk=None):
        self.principal = str(principal or "").strip().lower()
        self.role = str(role or "").strip().lower()
        self.workitems = workitems
        self.declarations = declarations if declarations is not None else projects.declarations()
        if runlog_root:
            resolved_runlog_root = runlog_root
        elif os.environ.get("OC_RUNLOG_ROOT"):
            # Explicit compatibility/test pin. Production composition uses Storage.
            resolved_runlog_root = os.environ["OC_RUNLOG_ROOT"]
        elif storage_port.configured():
            resolved_runlog_root = os.path.join(
                storage_port.provider_home("hermes"), "memories", "runlogs")
        else:
            raise ContextReadError(
                "Storage port is not configured; set OC_RUNLOG_ROOT only for an isolated test")
        self.runlog_root = os.path.abspath(os.path.expanduser(
            resolved_runlog_root))
        self.repo_root = os.path.abspath(repo_root or _repo.REPO)
        self._desk_resources = desk
        # Injectable only so selftests can prove fail-closed behaviour; production passes None.
        self._carrier_schemes = None if carrier_schemes is None else set(carrier_schemes)

    def carrier_schemes(self):
        if self._carrier_schemes is None:
            self._carrier_schemes = registry_schemes()
        return self._carrier_schemes

    def _workitems(self):
        if self.workitems is None:
            self.workitems = WorkItemObjectStore()
        return self.workitems

    def desk_resources(self):
        if self._desk_resources is None:
            self._desk_resources = desk_surface.DeskResources(self.principal)
        return self._desk_resources

    def _visible_projects(self, audience, allowed_project_refs):
        requested = {_project_slug(value) for value in (allowed_project_refs or [])}
        requested.discard("")
        if audience == "partner":
            public = {slug for slug, record in self.declarations.items()
                      if record.get("exposure") == "public"}
            return public & requested
        scoped = set(self.declarations)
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

    def _repo_path(self, url, visible):
        parsed = parse_any(url).parsed
        slug = parsed.netloc
        relative = parsed.path.lstrip("/")
        if (not _SLUG.fullmatch(slug or "") or slug not in visible or not relative
                or parsed.query or parsed.fragment):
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
        return path

    def _repo_part(self, url, visible, budget):
        path = self._repo_path(url, visible)
        if path is None:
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
        Artifact part already used; this promotes it to a first-class ref so work
        docs are reachable without wrapping them in an Artifact first.
        """
        resolved = self._repo_part(ref, visible, budget)
        if resolved is None:
            return self._not_found(ref)
        return {"ref": ref, "project_ref": "project://%s" % parsed.netloc,
                "content_type": resolved["content_type"], "content": resolved["content"],
                "truncated": resolved["truncated"], "bytes": resolved["bytes"]}

    def _work_ref(self, ref, parsed, visible, budget, audience):
        """`work://<project>/<unit>[/<file>]` -- a single-cycle Context in the central Memory space.

        The only difference from `_repo_ref`: the root isn't the project repo, it's
        `memory_space.root()`. Visibility is decided entirely by reusing `visible` (the project set)
        -- now that Memory is centralized, its visibility is just project visibility (owner only
        records who created something, it never gates who can read it; visibility runs through
        `project.members`).

        A directory ref (`work://p/wi_x-slug`, with no file part) returns a listing rather than a
        body -- that's the shape `context_state()` and the hand-side cache pull expect, and it
        doesn't consume any of the byte budget reserved for body content.
        """
        resolved = memory_space.resolve(ref)
        if resolved is None:
            return self._not_found(ref)
        slug = parsed.netloc
        if slug not in visible:
            return self._not_found(ref)
        if os.path.isdir(resolved):
            # Both sides go through `realpath`, for the same reason as `memory_center.read()`: `resolve()`
            # expands short names/symlinks but `os.walk` doesn't, and without normalizing both sides
            # the mismatch silently produces an empty listing.
            names = []
            prefix = os.path.realpath(resolved) + os.sep
            for full, rel in memory_space.iter_documents(slug):
                if os.path.realpath(full).startswith(prefix):
                    names.append(os.path.relpath(os.path.realpath(full),
                                                 os.path.realpath(resolved)).replace(os.sep, "/"))
            body = "\n".join(sorted(names))
            text, truncated, used = _trim(body, budget)
            return {"ref": ref, "project_ref": "project://%s" % slug,
                    "content_type": "text/plain", "content": text,
                    "truncated": truncated, "bytes": used}
        try:
            content = open(resolved, encoding="utf-8").read()
        except (OSError, UnicodeError):
            return self._not_found(ref)
        text, truncated, used = _trim(content, budget)
        return {"ref": ref, "project_ref": "project://%s" % slug,
                "content_type": "text/plain", "content": text,
                "truncated": truncated, "bytes": used}

    def _desk_ref(self, ref, parsed, visible, budget, audience):
        """Principal-scoped Central Desk body read.

        Project visibility is intentionally irrelevant:Desk is project-independent.
        Owner comparison and absence collapse happen inside ``DeskResources`` against
        the authenticated request principal.
        """
        del parsed, visible, audience
        return self.desk_resources().read_item(ref, byte_budget=budget)

    def _artifact(self, ref, parsed, visible, budget, audience):
        workitem_id = parsed.netloc
        artifact_id = parsed.path.lstrip("/")
        if (not _workitem_id_re().fullmatch(workitem_id or "")
                or not _ARTIFACT_ID.fullmatch(artifact_id or "")):
            return self._not_found(ref)
        try:
            workitem = self._workitems().get_by_id(workitem_id)
        except Exception:  # authority intentionally hides absence vs denial
            return self._not_found(ref)
        project_ref = workitem.get("project_ref")
        slug = _project_slug(project_ref)
        if slug not in visible or workitem.get("status") != "accepted":
            return self._not_found(ref)
        index_ref = workitem.get("artifact_index_ref")
        if not isinstance(index_ref, str) or not index_ref.startswith("work://%s/" % slug):
            return self._not_found(ref)
        resolved_index = memory_space.resolve(index_ref)
        if resolved_index is None:
            return self._not_found(ref)
        index_path = Path(resolved_index)
        try:
            index = yaml.safe_load(index_path.read_text(encoding="utf-8")) or {}
            if _repo.workitem_api().artifact_index_errors(index):
                return self._not_found(ref)
        except (OSError, UnicodeError, yaml.YAMLError, AttributeError):
            return self._not_found(ref)
        workitem_ref = "workitem://%s/%s" % (slug, workitem_id)
        if index.get("workitem_ref") != workitem_ref:
            return self._not_found(ref)
        artifact = next((item for item in index.get("artifacts") or []
                         if item.get("artifact_id") == artifact_id), None)
        if artifact is None:
            return self._not_found(ref)
        chunks = []
        refs = list(artifact.get("refs") or [])
        unresolved_count = max(0, len(refs) - MAX_REFS)
        used = 0
        truncated = False
        for url in refs[:MAX_REFS]:
            remaining = budget - used
            if remaining <= 0:
                truncated = True
                break
            content = None
            content_type = "text/plain"
            inner = parse_any(url)
            scheme = inner.scheme
            if scheme == "repo":
                resolved = self._repo_part(url, visible, remaining)
                if resolved:
                    content = resolved["content"]
                    content_type = resolved["content_type"]
            elif scheme == "memory":
                resolved = self._memory(url, inner.parsed, visible, remaining, audience)
                if not resolved.get("error"):
                    content = resolved["content"]
                    content_type = resolved["content_type"]
            elif scheme == "https":
                chunks.append({"content_type": "text/uri-list", "ref": url})
                continue
            if content is not None:
                text, cut, size = _trim(content, remaining)
                chunks.append({"content_type": content_type, "content": text, "ref": url})
                used += size
                truncated = truncated or cut
            else:
                unresolved_count += 1
        return {"ref": ref, "workitem_ref": workitem_ref, "project_ref": project_ref,
                "content_type": "application/vnd.one-creator.artifact+json",
                "artifact_id": artifact.get("artifact_id"), "title": artifact.get("title"),
                "summary": artifact.get("summary"),
                "producer_card_ref": artifact.get("producer_card_ref"),
                "producer_role_ref": artifact.get("producer_role_ref"),
                "verified_by_refs": list(artifact.get("verified_by_refs") or []),
                "parts": chunks, "unresolved_ref_count": unresolved_count,
                "truncated": truncated, "bytes": used}

    def read(self, refs, *, audience=None, visibility=None, allowed_project_refs=None,
             byte_budget=DEFAULT_BUDGET):
        # `visibility` is the correct name for this: it has always been the permission axis
        # {founder, partner} -- "what is the caller allowed to see," not MCP's
        # `annotations.audience` {user, assistant}, which means "who is this content meant for."
        # Two different concepts sharing the name "audience" is the single most misleading naming
        # collision in the context domain. The old name is kept as an alias, since `context_read`'s
        # tool signature is part of the Panel's contract and can't be changed unilaterally.
        audience = visibility if visibility is not None else (
            audience if audience is not None else "founder")
        if audience not in {"founder", "partner"}:
            raise ContextReadError("visibility must be founder or partner")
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
            # A single-cycle Context in the central Memory space. This case used to be entirely
            # missing here, while `work://` was already live in the workitem schema -- so
            # `context_read("work://...")` always returned not_found, indistinguishable from the
            # object simply not existing.
            "work": self._work_ref,
            "desk": self._desk_ref,
        }
        items = []
        remaining = byte_budget
        resolver = ContextRefResolver(schemes, declaration_api=_repo.context_api)
        for value in refs:
            ref = str(value or "").strip()
            resolved = resolver.resolve(ref)
            # Two gates, one outcome: declarations must expose the scheme AND this reader
            # must implement it. A declared-but-unimplemented carrier (status: planned)
            # therefore looks exactly like a missing object, never like a crash.
            handler = handlers.get(resolved.scheme) if resolved else None
            item = handler(ref, resolved.parsed, visible, remaining, audience) if handler else self._not_found(ref)
            items.append(item)
            remaining -= int(item.get("bytes") or 0)
        return {"ok": True, "items": items, "byte_budget": byte_budget,
                "bytes": byte_budget - remaining, "truncated": remaining <= 0}

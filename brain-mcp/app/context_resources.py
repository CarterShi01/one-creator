"""MCP **Resources** adapter over the Context reader.

Why Resources instead of Tool: `context_read` used to be implemented as an MCP **Tool**,
which meant everything Resources gives you for free had to be hand-built instead --
`resources/list` discoverability, `annotations` (audience/priority/lastModified), Resource
Templates, subscriptions, client cache negotiation. This wasn't a missing feature, it was
using the wrong primitive, so the feature had to be built by hand -- and every hand-built
version grows its own private vocabulary. This module switches back to the right
primitive.

Three boundaries, stated up front so future readers don't trip over them:

1. **Uniform fail-closed behavior (unchanged)**: an unregistered scheme, malformed
   syntax, an unimplemented carrier, and an object the caller can't see -- all four map to
   `ResourceNotFound`, never leaking which case actually happened.
   But a broken read gate itself is NOT the same as "the object doesn't exist" -- that's
   a deployment failure and must be raised as-is, never disguised as not_found.
2. **The two "audience" concepts are not the same thing** (a naming collision -- don't
   conflate them):
     - MCP's `annotations.audience` is in {user, assistant} -- who this content is *for*.
     - OC's `visibility` is in {founder, partner} -- what the caller is *allowed to see*
       (previously named audience).
   This module always uses `visibility` to mean the latter.
3. **Only enumerable things go in `resources/list`**: memory is a bounded, curated set and
   can be enumerated; repo/runlog/artifact are parameterized families (thousands of files
   per project) and only get a Resource Template. This is exactly why MCP separates
   `resources/list` from `resources/templates/list`.
"""
from __future__ import annotations

import os
from datetime import datetime, timezone

import _repo
import context_reader
import resource_contract as RESOURCE


ResourceNotFound = RESOURCE.ResourceNotFound


_MIME_BY_SUFFIX = {".md": "text/markdown", ".jsonl": "application/x-ndjson",
                   ".yaml": "application/yaml", ".yml": "application/yaml",
                   ".json": "application/json", ".py": "text/x-python"}

# The three named files of global memory -- a closed set, sourced from the same {name} shape check as context_api.
_GLOBAL_MEMORY = ("MEMORY.md", "USER.md", "global-notes.md")


def _api():
    return _repo.context_api()


def templates():
    """`resources/templates/list`. The declarations come from `context/api.py`; this module doesn't hold its own copy of the syntax."""
    return [{k: v for k, v in item.items() if k not in ("carrier", "carrier_status", "visibility", "status")}
            for item in _api().resource_templates()]


class ContextResources:
    def __init__(self, principal, role, *, reader=None):
        self.principal = str(principal or "").strip().lower()
        self.role = str(role or "").strip().lower()
        self._reader = reader

    def reader(self):
        if self._reader is None:
            self._reader = context_reader.ContextReader(self.principal, self.role)
        return self._reader

    # ── resources/list ────────────────────────────────────────────────────
    def list_(self, *, visibility="founder", allowed_project_refs=None):
        """List only the enumerable resources. Parameterized families go through templates()
        instead.

        The MCP spec explicitly allows results to vary by authorization (*"MAY vary
        by the authorization presented on the request"*), so narrowing this list by
        visibility isn't a spec violation -- it's exactly the usage the spec permits.
        """
        reader = self.reader()
        visible = reader._visible_projects(visibility, allowed_project_refs)
        out = []
        if visibility == "founder" and self.role == "cockpit":
            for name in _GLOBAL_MEMORY:
                out.append({
                    "uri": "memory://global/%s" % name,
                    "name": "global-memory-%s" % name[:-3].lower(),
                    "title": "全局记忆 · %s" % name,
                    "mimeType": "text/markdown",
                    "annotations": {"audience": ["assistant"], "priority": 0.9},
                })
        for slug in sorted(visible):
            out.append({
                "uri": "memory://project/%s" % slug,
                "name": "project-memory-%s" % slug,
                "title": "项目记忆 · %s" % slug,
                "mimeType": "text/markdown",
                "annotations": {"audience": ["assistant"], "priority": 0.7},
            })
        out.extend(self.reader().desk_resources().list_(visibility=visibility)["resources"])
        return {"resources": out}

    # ── resources/read ────────────────────────────────────────────────────
    def read(self, uri, *, visibility="founder", allowed_project_refs=None,
             byte_budget=context_reader.DEFAULT_BUDGET):
        """Convert a single ref into MCP `contents`. All four failure modes share one outward appearance."""
        parsed = _api().parse_ref(uri)
        if parsed is None:                      # unregistered scheme / malformed syntax
            raise ResourceNotFound(uri)
        result = self.reader().read([uri], audience=visibility,
                                    allowed_project_refs=allowed_project_refs,
                                    byte_budget=byte_budget)
        item = (result.get("items") or [None])[0]
        if not item or item.get("error"):       # unimplemented carrier / no permission / doesn't exist
            raise ResourceNotFound(uri)
        return {"contents": [self._content(uri, item, parsed)]}

    def _content(self, uri, item, parsed):
        block = {"uri": uri,
                 "mimeType": item.get("content_type") or self._mime(parsed),
                 "text": item.get("content")}
        if block["text"] is None:               # Artifact: multiple parts, serialized into one block
            import json
            block["text"] = json.dumps(
                {k: v for k, v in item.items() if k not in ("ref", "bytes")},
                ensure_ascii=False, indent=2)
        annotations = self._annotations(uri, parsed)
        modified = self._last_modified(item, parsed)
        if modified:
            annotations["lastModified"] = modified
        block["annotations"] = annotations
        if item.get("truncated"):
            # Truncation must be reported honestly -- truncating silently would make the recipient think they read the whole thing.
            block["_meta"] = {"one-creator/truncated": True,
                              "one-creator/bytes": item.get("bytes")}
        return block

    def _mime(self, parsed):
        path = parsed["params"].get("path") or parsed["params"].get("entry") or ""
        return _MIME_BY_SUFFIX.get(os.path.splitext(path)[1], "text/plain")

    def _annotations(self, uri, parsed):
        for template in _api().resource_templates():
            if template["uriTemplate"] == parsed["template"]:
                return dict(template.get("annotations") or {})
        # The memory://<project> shorthand has no template of its own; it borrows the annotation from the project-memory entry.
        return {"audience": ["assistant"], "priority": 0.7}

    def _last_modified(self, item, parsed):
        """The native MCP field used to judge freshness across time. Omitted entirely if it can't be determined -- never a fabricated timestamp."""
        if item.get("mtime_ns") is not None:
            stamp = datetime.fromtimestamp(
                item["mtime_ns"] / 1_000_000_000, tz=timezone.utc)
            return stamp.isoformat(timespec="seconds").replace("+00:00", "Z")
        path = self._local_path(item, parsed)
        if not path or not os.path.isfile(path):
            return None
        stamp = datetime.fromtimestamp(os.path.getmtime(path), tz=timezone.utc)
        return stamp.isoformat(timespec="seconds").replace("+00:00", "Z")

    def _local_path(self, item, parsed):
        reader = self.reader()
        params = parsed["params"]
        if parsed["scheme"] == "repo":
            resolved = reader._repo_path(
                "repo://%s/%s" % (params["project"], params["path"]),
                {params["project"]})
            return str(resolved) if resolved else None
        if parsed["scheme"] == "runlog":
            base = os.path.join(reader.runlog_root, params["project"])
            for candidate in ([params["entry"]] if os.path.splitext(params["entry"])[1]
                              else [params["entry"] + ".md", params["entry"] + ".jsonl"]):
                full = os.path.join(base, candidate)
                if os.path.isfile(full):
                    return full
        return None

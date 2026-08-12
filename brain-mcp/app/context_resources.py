"""An MCP Resources adapter over the Context reader.

Why Resources instead of a Tool: `context_read` used to be implemented as an MCP Tool, which meant
everything Resources gives for free had to be hand-built instead -- discoverability via
`resources/list`, `annotations` (audience/priority/lastModified), Resource Templates, subscriptions,
client cache negotiation. This wasn't a missing-feature problem, it was the wrong primitive, which
meant the feature had to be reinvented -- and every reinvention grows its own bespoke vocabulary. This
module switches back to the right primitive.

Three boundaries, stated up front so later readers don't trip on them:

1. Fail-closed looks the same everywhere: an unregistered scheme, invalid syntax, an unimplemented
   backing store, and an object the caller isn't allowed to see all produce the same
   `ResourceNotFound`, without leaking which one it was. But the read gate itself being broken is not
   the same as the object not existing: that's a deployment fault and must be raised as-is, never
   disguised as not_found.
2. Two different things are both called "audience" (a naming collision -- don't cross the wires):
   MCP's `annotations.audience` is one of {user, assistant} and describes who this content is meant
   for; OC's `visibility` is one of {founder, partner} and describes what the caller is allowed to
   see (an older name for the same concept was also "audience"). This module always uses
   `visibility` for the latter.
3. Only enumerable things go into `resources/list`: memory is a bounded, curated set and can be
   enumerated; repo/runlog/artifact are parameterized families (a project can have thousands of
   files), so they only ever get a Resource Template. This is exactly why MCP separates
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

# The three named files of global memory -- a closed set, sharing its {name} shape check with
# context_api.
_GLOBAL_MEMORY = ("MEMORY.md", "USER.md", "global-notes.md")


def _api():
    return _repo.context_api()


def templates():
    """`resources/templates/list`. The declaration source is `context/api.py`; this module never keeps its own copy of the syntax."""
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
        """Lists only enumerable resources. Parameterized families go through templates() instead.

        The MCP spec explicitly allows results to vary by authorization (*"MAY vary by the
        authorization presented on the request"*), so narrowing the list by visibility isn't a
        deviation -- it's exactly what the spec permits.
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
        """A single ref -> MCP `contents`. All four failure modes look identical from the outside."""
        parsed = _api().parse_ref(uri)
        if parsed is None:                      # unregistered scheme / invalid syntax
            raise ResourceNotFound(uri)
        result = self.reader().read([uri], audience=visibility,
                                    allowed_project_refs=allowed_project_refs,
                                    byte_budget=byte_budget)
        item = (result.get("items") or [None])[0]
        if not item or item.get("error"):       # backing store not implemented / no permission / doesn't exist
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
            # Truncation has to be reported honestly -- a silent truncation would let the recipient believe
            # they read everything.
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
        # The memory://<project> shorthand has no template of its own; it borrows the annotation from the
        # project-memory entry.
        return {"audience": ["assistant"], "priority": 0.7}

    def _last_modified(self, item, parsed):
        """The native MCP field used to judge freshness across time. Left out entirely when unavailable -- never fabricate a timestamp."""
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

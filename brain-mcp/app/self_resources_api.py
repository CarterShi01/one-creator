"""MCP binding for the ``system://`` locator index.

This is the only Resource that is not owned by a Domain, because it is the
index *of* the Domains and of every other layer. It serves a compiled read-only
projection (``self-index.v1.json``); it owns no facts, accepts no writes, and
holds no business data -- only where things live and who owns them.

Two views, deliberately not one:

* ``system://index`` is a header -- layer table, counts, ambiguities, digest.
  It is what a navigator reads first, and it stays small on purpose.
* ``system://layer/{layer}`` is one slice of entries. Slicing is what keeps an
  answer cheap; serving the whole index in one read would defeat the artifact.
"""
from __future__ import annotations

import json
from pathlib import Path

import resource_contract as RESOURCE

INDEX_PATH = (Path(__file__).resolve().parent / "semantic" / "dist"
              / "self-index.v1.json")


# Shares the contract's absence signal so the server's one registration path
# handles a missing index the same way it handles any absent Resource surface.
SelfIndexUnavailable = RESOURCE.ResourceSurfaceUnavailable


def load(path: Path = INDEX_PATH) -> dict:
    if not path.is_file():
        raise SelfIndexUnavailable(
            f"{path} is absent; run brain-mcp/ops/compile-self-index.py")
    return json.loads(path.read_text(encoding="utf-8"))


def header(document: dict) -> dict:
    """The small first read: what exists, how big, and what does not resolve."""
    counts: dict[str, int] = {}
    for entry in document.get("entries") or ():
        counts[entry["layer"]] = counts.get(entry["layer"], 0) + 1
    return {
        "schema": document.get("schema"),
        "content_digest": document.get("content_digest"),
        "source_count": len(document.get("sources") or ()),
        "layers": [
            {**layer, "entries": counts.get(layer["id"], 0),
             "read": f"system://layer/{layer['id']}"}
            for layer in document.get("layers") or ()
        ],
        # Reported, never guessed: a join that does not resolve is a fact about
        # the system, and the regression gate only lets this list shrink.
        "ambiguities": document.get("ambiguities") or [],
    }


def layer(document: dict, name: str) -> dict:
    known = {item["id"] for item in document.get("layers") or ()}
    if name not in known:
        raise ValueError("unknown layer: %s" % name)
    return {
        "schema": document.get("schema"),
        "layer": name,
        "entries": [entry for entry in document.get("entries") or ()
                    if entry["layer"] == name],
    }


def _text(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def register(mcp, *, io, principal=None, role=None, path: Path = INDEX_PATH):
    # The index carries structure, never business data, so it is not scoped by
    # principal: hiding where a Domain lives would not protect anything, and
    # authorization still happens at the operation being located.
    del principal, role
    if not hasattr(mcp, "resource"):
        raise SelfIndexUnavailable(
            "FastMCP instance has no .resource(); system:// cannot be registered.")

    def _header() -> str:
        return _text(header(load(path)))

    def _layer(name: str) -> str:
        try:
            return _text(layer(load(path), name))
        except ValueError:
            raise ValueError("resource not found: system://layer/%s" % name) from None

    @mcp.resource("system://index")
    async def system_index() -> str:
        return await io(_header)

    @mcp.resource("system://layer/{layer}")
    async def system_layer(layer: str) -> str:
        return await io(_layer, layer)

    document = load(path)
    return {"entries": len(document.get("entries") or ()),
            "layers": len(document.get("layers") or ()),
            "ambiguities": len(document.get("ambiguities") or ())}


__all__ = ["INDEX_PATH", "SelfIndexUnavailable", "header", "layer", "load",
           "register"]

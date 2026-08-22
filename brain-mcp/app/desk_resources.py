"""MCP Resource adapter for principal-scoped ``desk://`` file refs."""
from __future__ import annotations

import base64
import json
from datetime import datetime, timezone

import oc_app_bridge
import principal_ctx as PC
import resource_contract as RESOURCE
import storage_port


ResourceNotFound = RESOURCE.ResourceNotFound
_BINARY_MIME = "application/vnd.one-creator.desk-file+json"
_TEXT_MIMES = ("application/json", "application/yaml", "application/x-ndjson")


def templates():
    """Return the one declaration-owned Desk template, without copying syntax."""
    return [{"name": "central-desk", "uriTemplate": "desk://{principal}/{path}",
             "title": "Central Desk", "mimeType": "application/octet-stream"}]


class DeskResources:
    def __init__(self, principal, *, desk_factory=None, reader=None):
        self.principal = PC.normalize(principal)
        self._factory = desk_factory or (lambda owner, audit=None:
                                         oc_app_bridge.desk_factory(owner, audit=audit))
        self._reader = reader or (lambda desk, path, *, byte_budget:
                                  desk.read(path, byte_budget=byte_budget))

    def owner(self):
        owner = PC.normalize(PC.current_or(self.principal))
        if not owner:
            raise ResourceNotFound("desk")
        return owner

    def _parsed(self, uri):
        try:
            principal, path = _parse_desk_ref(uri)
        except (LookupError, ValueError):
            raise ResourceNotFound(uri)
        if principal != self.owner():
            # Deliberately indistinguishable from an absent file.
            raise ResourceNotFound(uri)
        return {"principal": principal, "path": path}

    def desk(self):
        return self._factory(self.owner(), audit=None)

    @staticmethod
    def _item(uri, result):
        data = result.get("data") or b""
        mime = result.get("mime_type") or "application/octet-stream"
        textual = mime.startswith("text/") or mime in _TEXT_MIMES
        content = None
        if textual:
            try:
                content = data.decode("utf-8")
            except UnicodeDecodeError:
                pass
        content_type = mime
        if content is None:
            content_type = _BINARY_MIME
            content = json.dumps({
                "encoding": "base64", "mime_type": mime,
                "data": base64.b64encode(data).decode("ascii"),
            }, ensure_ascii=False)
        return {
            "ref": uri, "content_type": content_type, "content": content,
            "bytes": len(data), "size": int(result.get("size") or 0),
            "truncated": bool(result.get("truncated")), "etag": result.get("etag"),
            "mtime_ns": result.get("mtime_ns"),
        }

    def read_item(self, uri, *, byte_budget=256 * 1024):
        try:
            params = self._parsed(uri)
            result = self._reader(self.desk(), params["path"], byte_budget=byte_budget)
            return self._item(uri, result)
        except ResourceNotFound:
            return {"ref": uri, "error": "not_found"}
        except Exception as error:  # noqa: BLE001
            if storage_port.desk_error_code(error) in {"not_found", "invalid_request"}:
                return {"ref": uri, "error": "not_found"}
            raise

    def read(self, uri, *, byte_budget=256 * 1024):
        item = self.read_item(uri, byte_budget=byte_budget)
        if item.get("error"):
            raise ResourceNotFound(uri)
        annotations = {"audience": ["user", "assistant"], "priority": 0.6}
        if item.get("mtime_ns") is not None:
            annotations["lastModified"] = datetime.fromtimestamp(
                item["mtime_ns"] / 1_000_000_000, tz=timezone.utc
            ).isoformat(timespec="seconds").replace("+00:00", "Z")
        block = {"uri": uri, "mimeType": item["content_type"],
                 "text": item["content"], "annotations": annotations}
        if item.get("truncated"):
            block["_meta"] = {"one-creator/truncated": True,
                              "one-creator/bytes": item.get("bytes"),
                              "one-creator/size": item.get("size"),
                              "one-creator/etag": item.get("etag")}
        return {"contents": [block]}

    def list_(self, *, visibility="founder"):
        del visibility
        owner = self.owner()
        return {"resources": [{
            "uri": "desk://%s/" % owner,
            "name": "central-desk-%s" % owner,
            "title": "Central Desk · %s" % owner,
            "mimeType": "inode/directory",
            "annotations": {"audience": ["user", "assistant"], "priority": 0.6},
        }]}


def _parse_desk_ref(uri):
    """Parse a Desk resource without retaining the removed Desk package."""
    from urllib.parse import unquote, urlsplit
    parsed = urlsplit(str(uri))
    if parsed.scheme != "desk" or not parsed.netloc or parsed.query or parsed.fragment:
        raise ValueError(uri)
    if "%2f" in parsed.path.lower():
        raise ValueError(uri)
    principal, path = parsed.netloc, unquote(parsed.path.lstrip("/"))
    if not principal or path.startswith("/") or "\\x00" in path:
        raise ValueError(uri)
    return principal, path


__all__ = ["DeskResources", "ResourceNotFound", "templates"]

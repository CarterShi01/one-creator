"""Principal-scoped MCP tools for Central Desk.

The request never supplies an owner.  The only tenancy input is the authenticated
``principal_ctx`` (or the process principal for local stdio), and the Storage port
returns a handle already rooted inside that principal's Desk.
"""
from __future__ import annotations

import base64
import binascii
import json
import os
from datetime import datetime, timezone

import atomic_file
import mutation_contract as MUTATION
import principal_ctx as PC
import storage_port


TOOLS = frozenset({
    "desk_list", "desk_stat", "desk_read", "desk_write",
    "desk_mkdir", "desk_move", "desk_trash", "desk_restore",
})
MAX_LIST_ITEMS = 1000
DEFAULT_LIST_ITEMS = 200
MAX_READ_BYTES = 1024 * 1024
DEFAULT_READ_BYTES = 256 * 1024
MAX_WRITE_BYTES = 8 * 1024 * 1024
_TEXT_MIMES = ("application/json", "application/yaml", "application/x-ndjson")


def _principal(register_principal):
    value = PC.normalize(PC.current_or(register_principal))
    if not value:
        raise PC.PrincipalMissing("Central Desk requires an authenticated principal")
    return value


def _audit_to_storage(envelope):
    """Append only a fixed, content-free Desk audit envelope."""
    row = {
        "ts": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "principal": str(envelope.get("principal") or "")[:64],
        "hand": str(os.environ.get("OC_HAND_LABEL") or "(unlabeled)")[:64],
        "op": str(envelope.get("op") or "")[:32],
        "ref": str(envelope.get("ref") or "")[:2048],
        "bytes": int(envelope.get("bytes") or 0),
        "outcome": str(envelope.get("outcome") or "")[:32],
    }
    for key in ("etag", "target_ref", "trash_id"):
        if envelope.get(key) is not None:
            row[key] = str(envelope[key])[:2048]
    path = os.path.join(storage_port.container("ledger.audit"), "desk.jsonl")
    with atomic_file.file_lock(path + ".lock"):
        atomic_file.append_text(path, json.dumps(row, ensure_ascii=False) + "\n")


def _shape(error):
    code = storage_port.desk_error_code(error)
    if code == "not_found":
        return {"ok": False, "error": {"code": "not_found", "message": "Desk entry not found"}}
    if code == "conflict":
        return {"ok": False, "error": {"code": "conflict", "message": str(error)}}
    if code == "quota_exceeded":
        return {"ok": False, "error": {"code": "quota_exceeded", "message": str(error)}}
    if code == "invalid_request":
        return {"ok": False, "error": {"code": "invalid_request", "message": str(error)}}
    if code == "audit_failed":
        return {"ok": False, "committed": True,
                "error": {"code": "audit_failed",
                          "message": "Desk mutation committed, but audit persistence failed"}}
    if isinstance(error, PC.PrincipalMissing):
        return {"ok": False, "error": {"code": "unauthenticated",
                                         "message": "Central Desk requires authentication"}}
    return {"ok": False, "error": {"code": "unavailable",
                                     "message": "Central Desk is unavailable"}}


def _decode(content, encoding):
    if encoding == "utf-8":
        payload = str(content).encode("utf-8")
    elif encoding == "base64":
        try:
            payload = base64.b64decode(str(content), validate=True)
        except (ValueError, binascii.Error) as exc:
            raise ValueError("content is not valid base64") from exc
    else:
        raise ValueError("encoding must be utf-8 or base64")
    if len(payload) > MAX_WRITE_BYTES:
        raise ValueError("MCP Desk write exceeds %d bytes" % MAX_WRITE_BYTES)
    return payload


def _read_payload(result):
    data = result.pop("data")
    mime = result.get("mime_type") or "application/octet-stream"
    textual = mime.startswith("text/") or mime in _TEXT_MIMES
    if textual:
        try:
            result["content"] = data.decode("utf-8")
            result["encoding"] = "utf-8"
            return result
        except UnicodeDecodeError:
            pass
    result["content"] = base64.b64encode(data).decode("ascii")
    result["encoding"] = "base64"
    return result


def register(mcp, *, io, principal, role=None, tools=None, desk_factory=None,
             audit_sink=None, operations=None):
    """Register the requested Desk subset.  ``role`` never changes Desk authority."""
    del role
    allowed = set(tools or TOOLS)
    factory = desk_factory or storage_port.desk
    sink = audit_sink or _audit_to_storage
    use_cases = dict(operations or {})

    def expose(name):
        return mcp.tool() if name in allowed else (lambda fn: fn)

    def handle():
        owner = _principal(principal)
        return factory(owner, audit=sink)

    async def operation(name, *args, **kwargs):
        """Invoke a migrated use case over the host-bound Desk repository."""
        if use_cases:
            return await io(use_cases[name], handle(), *args, **kwargs)
        # Kept solely for direct/offline compatibility injection. Production
        # server wiring always supplies the migrated use-case map.
        return await io(getattr(handle(), name), *args, **kwargs)

    @expose("desk_list")
    async def desk_list(path: str = "", limit: int = DEFAULT_LIST_ITEMS) -> dict:
        """List one directory in the authenticated principal's Central Desk."""
        try:
            if type(limit) is not int or limit < 1 or limit > MAX_LIST_ITEMS:
                raise ValueError("limit must be 1-%d" % MAX_LIST_ITEMS)
            if use_cases:
                result = await operation("list", path, limit=MAX_LIST_ITEMS)
                rows = result["entries"]
            else:
                rows = await io(handle().list, path)
            return {"ok": True, "entries": rows[:limit], "count": min(len(rows), limit),
                    "truncated": len(rows) > limit}
        except Exception as error:  # noqa: BLE001
            return _shape(error)

    @expose("desk_stat")
    async def desk_stat(path: str = "") -> dict:
        """Read metadata and strong etag for a Desk file or directory."""
        try:
            entry = await operation("stat", path) if use_cases else await io(handle().stat, path)
            return {"ok": True, "entry": entry}
        except Exception as error:  # noqa: BLE001
            return _shape(error)

    @expose("desk_read")
    async def desk_read(path: str, byte_budget: int = DEFAULT_READ_BYTES) -> dict:
        """Read a bounded file body; binary content is returned as base64."""
        try:
            if type(byte_budget) is not int or not 0 <= byte_budget <= MAX_READ_BYTES:
                raise ValueError("byte_budget must be 0-%d" % MAX_READ_BYTES)
            result = (await operation("read", path, byte_budget=byte_budget)
                      if use_cases else await io(handle().read, path, byte_budget=byte_budget))
            return {"ok": True, "file": _read_payload(dict(result))}
        except Exception as error:  # noqa: BLE001
            return _shape(error)

    @expose("desk_write")
    async def desk_write(path: str, content: str, encoding: str = "utf-8",
                         expected_etag: str | None = None) -> dict:
        """Create or CAS-replace a file.  Owner is never a request parameter."""
        try:
            payload = _decode(content, encoding)
            entry = await MUTATION.execute_async(
                "desk_write", operation, "write", path, payload,
                expected_etag=expected_etag)
            return {"ok": True, "entry": entry}
        except Exception as error:  # noqa: BLE001
            return _shape(error)

    @expose("desk_mkdir")
    async def desk_mkdir(path: str) -> dict:
        """Create a Desk directory (including missing parents)."""
        try:
            return {"ok": True, "entry": await MUTATION.execute_async(
                "desk_mkdir", operation, "mkdir", path)}
        except Exception as error:  # noqa: BLE001
            return _shape(error)

    @expose("desk_move")
    async def desk_move(source: str, target: str, expected_etag: str) -> dict:
        """CAS-move one entry inside the same principal Desk."""
        try:
            entry = await MUTATION.execute_async(
                "desk_move", operation, "move", source, target,
                expected_etag=expected_etag)
            return {"ok": True, "entry": entry}
        except Exception as error:  # noqa: BLE001
            return _shape(error)

    @expose("desk_trash")
    async def desk_trash(path: str, expected_etag: str) -> dict:
        """Move one entry to recoverable trash; permanent delete is not exposed."""
        try:
            return {"ok": True, "trash": await MUTATION.execute_async(
                "desk_trash", operation, "trash", path,
                expected_etag=expected_etag)}
        except Exception as error:  # noqa: BLE001
            return _shape(error)

    @expose("desk_restore")
    async def desk_restore(trash_id: str) -> dict:
        """Restore a trashed entry to its original path without overwriting."""
        try:
            return {"ok": True, "entry": await MUTATION.execute_async(
                "desk_restore", operation, "restore", trash_id)}
        except Exception as error:  # noqa: BLE001
            return _shape(error)

    return {"tools": len(allowed & TOOLS)}


__all__ = ["TOOLS", "register"]

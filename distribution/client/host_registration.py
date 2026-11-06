"""Selective native MCP entries, using the existing OC managed-block contract."""

from __future__ import annotations

import json
from pathlib import Path
import re

from .state.layout import atomic_private_write


def _toml(value):
    import tomllib
    return tomllib.loads(value)


def _read(path):
    if any(p.is_symlink() or (hasattr(p, "is_junction") and p.is_junction()) for p in (path, *path.parents)):
        raise RuntimeError("Host configuration cannot be a symbolic link or junction")
    if path.exists() and (not path.is_file() or path.stat().st_size > 1024 * 1024):
        raise RuntimeError("Host configuration is not a bounded regular file")
    return path.read_text(encoding="utf-8") if path.exists() else ""


def _receipt_path(client_root, target):
    return client_root / "installations" / "host-mcp" / (target + ".json")


def _block(transport):
    return ('# BEGIN OC managed MCP: oc-app\n[mcp_servers."oc-app"]\n'
            + "command = " + json.dumps(transport["command"]) + "\n"
            + "args = " + json.dumps(transport["args"]) + "\n"
            + "# END OC managed MCP: oc-app\n")


def register(target, declaration, *, client_root, home):
    if target not in {"claude-code", "codex", "mcp"}:
        raise ValueError("Unsupported native MCP target")
    transport = declaration.get("transport")
    if (not isinstance(transport, dict) or transport.get("type") != "stdio"
            or not isinstance(transport.get("command"), str)
            or not isinstance(transport.get("args"), list)
            or not all(isinstance(a, str) for a in transport["args"])):
        raise ValueError("Invalid owned MCP transport declaration")
    receipt_path = _receipt_path(client_root, target)
    previous = json.loads(_read(receipt_path)) if receipt_path.exists() else None
    expected = previous.get("transport") if previous else None
    if previous and (previous.get("schema") != "oc.host-mcp-entry/1" or previous.get("target") != target):
        raise RuntimeError("Existing native MCP receipt is invalid")
    if target == "claude-code":
        path = home / ".claude.json"
        source = _read(path)
        document = json.loads(source) if source else {}
        if not isinstance(document, dict) or not isinstance(document.get("mcpServers", {}), dict):
            raise RuntimeError("Existing Claude configuration is invalid")
        servers = document.setdefault("mcpServers", {})
        current = servers.get("oc-app")
        desired = {"type": "stdio", "command": transport["command"], "args": transport["args"]}
        if current is not None and current != desired and current != expected:
            raise RuntimeError("Existing Claude oc-app registration is not owned; preserved")
        servers["oc-app"] = desired
        payload = json.dumps(document, indent=2, ensure_ascii=False) + "\n"
    elif target == "codex":
        path = home / ".codex" / "config.toml"
        source = _read(path)
        parsed = _toml(source)
        current = (parsed.get("mcp_servers") or {}).get("oc-app")
        desired = {"command": transport["command"], "args": transport["args"]}
        if current is not None:
            if current != desired and current != expected:
                raise RuntimeError("Existing Codex oc-app registration is not owned; preserved")
            pattern = r'(?m)^# BEGIN OC managed MCP: oc-app\n.*?^# END OC managed MCP: oc-app\n?'
            matches = list(re.finditer(pattern, source, flags=re.DOTALL))
            if len(matches) != 1:
                raise RuntimeError("Existing Codex managed block is missing or ambiguous; preserved")
            source = source[:matches[0].start()] + source[matches[0].end():]
        elif "OC managed MCP: oc-app" in source:
            raise RuntimeError("Existing Codex managed markers have drifted; preserved")
        payload = source.rstrip("\r\n") + ("\n\n" if source.strip() else "") + _block(transport)
        _toml(payload)
    else:
        path = client_root / "host-mcp-registration.json"
        source = _read(path)
        if source and json.loads(source) != declaration:
            current = json.loads(source).get("transport", {})
            if expected != {"command": current.get("command"), "args": current.get("args")}:
                raise RuntimeError("Existing generic MCP declaration is not owned; preserved")
        payload = json.dumps(declaration, indent=2, ensure_ascii=False) + "\n"
    if not path.exists() or path.read_text(encoding="utf-8") != payload:
        atomic_private_write(path, payload.encode(), private_parent=False)
    saved_transport = ({"type": "stdio", "command": transport["command"], "args": transport["args"]}
                       if target == "claude-code" else {"command": transport["command"], "args": transport["args"]})
    atomic_private_write(receipt_path, (json.dumps({
        "schema": "oc.host-mcp-entry/1", "target": target, "path": str(path),
        "transport": saved_transport,
    }, sort_keys=True) + "\n").encode())
    return {"target": target, "registrationState": "registered", "sessionsOwned": False}


def remove_all(*, client_root, home):
    for target in ("claude-code", "codex", "mcp"):
        receipt_path = _receipt_path(client_root, target)
        if not receipt_path.exists():
            continue
        receipt = json.loads(_read(receipt_path))
        if receipt.get("schema") != "oc.host-mcp-entry/1" or receipt.get("target") != target:
            raise RuntimeError("Native MCP receipt is invalid; preserved")
        path = {"claude-code": home / ".claude.json", "codex": home / ".codex" / "config.toml",
                "mcp": client_root / "host-mcp-registration.json"}[target]
        if receipt.get("path") != str(path):
            raise RuntimeError("Native MCP receipt path is not owned; preserved")
        source = _read(path)
        if source:
            if target == "claude-code":
                value = json.loads(source)
                servers = value.get("mcpServers", {})
                if servers.get("oc-app") != receipt["transport"]:
                    raise RuntimeError("Claude MCP entry has drifted; preserved")
                del servers["oc-app"]
                atomic_private_write(path, (json.dumps(value, indent=2) + "\n").encode(), private_parent=False)
            elif target == "codex":
                if (_toml(source).get("mcp_servers") or {}).get("oc-app") != receipt["transport"]:
                    raise RuntimeError("Codex MCP entry has drifted; preserved")
                block = _block(receipt["transport"])
                if source.count(block) != 1:
                    raise RuntimeError("Codex managed block has drifted; preserved")
                atomic_private_write(path, source.replace(block, "").encode(), private_parent=False)
            else:
                transport = json.loads(source).get("transport", {})
                if {"command": transport.get("command"), "args": transport.get("args")} != receipt["transport"]:
                    raise RuntimeError("Generic MCP declaration has drifted; preserved")
                path.unlink()
        receipt_path.unlink()

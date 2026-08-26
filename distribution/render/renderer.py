"""Deterministic per-target renderer for the bootstrap installation.

The tree carries only what a host cannot get live from oc_app: the MCP
registration, the plugin/marketplace manifest, the host-native lifecycle hooks,
and the installation plan.  Agent interface content (profiles, commands, skills)
is served live over MCP and is no longer rendered here.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import yaml

from model.rendered_tree import RenderedFile, RenderedTree


DIST = Path(__file__).resolve().parents[1]
if str(DIST / "targets") not in sys.path:
    sys.path.insert(0, str(DIST / "targets"))
from loader import load as load_target  # noqa:E402

TARGET_HAND = {"claude-code": "claude-code", "codex": "codex", "hermes": "hermes"}


def render(plan, target: str | None = None) -> RenderedTree:
    target = target or plan.target
    files: list[RenderedFile] = []
    server_map = {server["ref"]: server for server in plan.mcp_registrations}

    if target == "claude-code":
        mcp = {ref.split("/")[-1]: _server_config(
            server, client_bridge="${CLAUDE_PLUGIN_ROOT}/oc/client-mcp-bridge.py")
            for ref, server in server_map.items()}
        files.append(RenderedFile(".mcp.json", _json({"mcpServers": mcp}), "distribution://mcp"))
        files.append(RenderedFile(".claude-plugin/plugin.json",
                                  _json(_plugin_manifest(target, plan.release_digest)),
                                  "distribution://plugin"))
        files.extend(_claude_lifecycle())
        plan_path = "oc/installation-plan.json"
    elif target == "codex":
        prefix = "plugins/one-creator"
        codex_mcp = {ref.split("/")[-1]: _codex_server_config(
            server, client_bridge="${PLUGIN_ROOT}/oc/client-mcp-bridge.py")
                     for ref, server in server_map.items()}
        files.append(RenderedFile(f"{prefix}/.mcp.json", _json({"mcp_servers": codex_mcp}),
                                  "distribution://mcp"))
        files.append(RenderedFile(f"{prefix}/.codex-plugin/plugin.json",
                                  _json(_plugin_manifest(target, plan.release_digest)),
                                  "distribution://plugin"))
        files.extend(_codex_lifecycle(prefix))
        marketplace = {
            "name": load_target(target)["plugin"]["marketplace_name"],
            "interface": {"displayName": "One Creator"},
            "plugins": [{"name": "one-creator",
                         "source": {"source": "local", "path": "./plugins/one-creator"},
                         "policy": {"installation": "AVAILABLE",
                                    "authentication": "ON_INSTALL"},
                         "category": "Productivity"}],
        }
        files.append(RenderedFile(".agents/plugins/marketplace.json", _json(marketplace),
                                  "distribution://marketplace"))
        plan_path = f"{prefix}/oc/installation-plan.json"
    else:  # hermes: register oc_app at a base config, not per-profile
        hermes_mcp = {ref.split("/")[-1]: _server_config(server)
                      for ref, server in server_map.items()}
        files.append(RenderedFile("config.overrides.yaml", _yaml({"mcp_servers": hermes_mcp}),
                                  "distribution://mcp"))
        plan_path = "oc/installation-plan.json"

    files.append(RenderedFile(plan_path, _json(plan.to_dict()), "distribution://plan"))
    final_files = _merge(files)
    effective_digest = "sha256:" + hashlib.sha256(json.dumps({
        "plan": plan.release_digest,
        "files": [(item.path, hashlib.sha256(item.body).hexdigest(), item.mode)
                  for item in final_files],
    }, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return RenderedTree(
        target=target, scope=plan.scope, plan_digest=plan.release_digest,
        release_digest=effective_digest, profiles=plan.profiles,
        entrypoints=plan.entrypoints, files=final_files,
        mcp_servers=tuple(server_map[key] for key in sorted(server_map)),
        degradations=plan.degradations,
    )


def _merge(files: list[RenderedFile]) -> tuple[RenderedFile, ...]:
    merged: dict[str, RenderedFile] = {}
    for item in files:
        previous = merged.get(item.path)
        if previous and previous.body != item.body:
            raise ValueError(f"renderer path collision with different content: {item.path}")
        if previous:
            item = RenderedFile(item.path, item.body,
                                ",".join(sorted({*previous.owner.split(","), item.owner})),
                                item.mode)
        merged[item.path] = item
    return tuple(merged[path] for path in sorted(merged))


def _claude_lifecycle() -> list[RenderedFile]:
    out = []
    policy_root = DIST / "lifecycle" / "policy"
    for source in sorted(policy_root.glob("*.py")):
        out.append(RenderedFile(f"hooks/lib/{source.name}", source.read_bytes(),
                                "distribution://lifecycle-policy", 0o755))
    resolver = DIST / "client" / "project_root.py"
    out.append(RenderedFile("hooks/lib/project_root.py", resolver.read_bytes(),
                            "distribution://oc-client", 0o755))
    bridge = DIST / "client" / "mcp_bridge.py"
    out.append(RenderedFile("oc/client-mcp-bridge.py", bridge.read_bytes(),
                            "distribution://oc-client", 0o755))
    root = DIST / "lifecycle" / "claude_code"
    for source in sorted(root.rglob("*")):
        if source.is_file() and "__pycache__" not in source.parts and source.suffix != ".pyc":
            rel = source.relative_to(root).as_posix()
            out.append(RenderedFile(f"hooks/{rel}", source.read_bytes(),
                                    "distribution://lifecycle",
                                    0o755 if source.suffix in (".sh", ".py") else 0o644))
    hooks = {"hooks": {
        "SessionStart": [{"hooks": [
            {"type": "command", "command": "${CLAUDE_PLUGIN_ROOT}/hooks/session-start.sh"}]}]}}
    out.append(RenderedFile("hooks/hooks.json", _json(hooks), "distribution://lifecycle"))
    return out


def _codex_lifecycle(prefix: str) -> list[RenderedFile]:
    out = []
    policy_root = DIST / "lifecycle" / "policy"
    for name in ("oc_project.py", "project_context.py"):
        source = policy_root / name
        if source.is_file():
            out.append(RenderedFile(f"{prefix}/hooks/lib/{name}", source.read_bytes(),
                                    "distribution://lifecycle-policy", 0o755))
    resolver = DIST / "client" / "project_root.py"
    out.append(RenderedFile(f"{prefix}/hooks/lib/project_root.py", resolver.read_bytes(),
                            "distribution://oc-client", 0o755))
    bridge = DIST / "client" / "mcp_bridge.py"
    out.append(RenderedFile(f"{prefix}/oc/client-mcp-bridge.py", bridge.read_bytes(),
                            "distribution://oc-client", 0o755))
    root = DIST / "lifecycle" / "codex"
    for source in sorted(root.rglob("*")):
        if source.is_file() and "__pycache__" not in source.parts and source.suffix != ".pyc":
            rel = source.relative_to(root).as_posix()
            out.append(RenderedFile(f"{prefix}/hooks/{rel}", source.read_bytes(),
                                    "distribution://lifecycle",
                                    0o755 if source.suffix in (".sh", ".py") else 0o644))
    hooks = {"hooks": {"SessionStart": [{"hooks": [{
        "type": "command",
        "command": "${PLUGIN_ROOT}/hooks/session-start.sh",
        "statusMessage": "Loading OC project context",
    }]}]}}
    out.append(RenderedFile(f"{prefix}/hooks/hooks.json", _json(hooks),
                            "distribution://lifecycle"))
    return out


def _plugin_manifest(target: str, release_digest: str) -> dict:
    manifest = {
        "name": "one-creator",
        "version": _semver(release_digest),
        "description": "OC's live agent interface, reached over the oc_app MCP endpoint.",
        "author": {"name": "One Creator"},
        "license": "Proprietary",
    }
    if target == "codex":
        manifest.update({
            "mcpServers": "./.mcp.json", "hooks": "./hooks/hooks.json",
            "interface": {"displayName": "One Creator",
                          "shortDescription": "OC agent interface",
                          "longDescription": "OC roles, workflows and tools served live over the oc_app MCP endpoint.",
                          "developerName": "One Creator", "category": "Productivity",
                          "capabilities": ["Interactive", "Read", "Write"]},
        })
    return manifest


def _semver(release_digest: str) -> str:
    return "0.1.0+oc." + release_digest.split(":", 1)[-1][:12]


def _server_config(server: dict, *, client_bridge: str | None = None) -> dict:
    if server["ref"] == "mcp-server://oc-app" and client_bridge:
        return {"command": "python3", "args": [client_bridge]}
    endpoint = _transport_endpoint(server)
    transport = (server.get("transports") or ["stdio"])[0]
    if transport in ("http", "streamable-http"):
        config = {"type": "http", "url": endpoint}
        if server["ref"] == "mcp-server://oc-app":
            config["headers"] = {"Authorization": "Bearer ${OC_TOKEN}"}
        return config
    parts = endpoint.split()
    return {"command": parts[0] if parts else "", "args": parts[1:]}


def _codex_server_config(server: dict, *, client_bridge: str | None = None) -> dict:
    if server["ref"] == "mcp-server://oc-app" and client_bridge:
        return {"command": "python3", "args": [client_bridge]}
    endpoint = _transport_endpoint(server)
    transport = (server.get("transports") or ["stdio"])[0]
    if transport in ("http", "streamable-http"):
        config = {"url": endpoint}
    else:
        parts = endpoint.split()
        config = {"command": parts[0] if parts else "", "args": parts[1:]}
    if server["ref"] == "mcp-server://oc-app":
        config["bearer_token_env_var"] = "OC_TOKEN"
    return config


def _transport_endpoint(server: dict) -> str:
    endpoint = server.get("endpoint_template") or ""
    if server["ref"] == "mcp-server://oc-app":
        return endpoint.rstrip("/") + "/mcp"
    return endpoint


def _json(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()


def _yaml(value: object) -> bytes:
    return yaml.safe_dump(value, allow_unicode=True, sort_keys=False).encode()


__all__ = ["TARGET_HAND", "render"]

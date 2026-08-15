"""Deterministic target renderers over resolved profiles."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from model.installation_plan import InstallationPlan, PlannedFile


TARGET_HAND = {"claude-code": "claude-code", "codex": "codex", "hermes": "hermes"}


def render(target: str, release_root: Path, profiles, release_digest: str) -> InstallationPlan:
    if target not in TARGET_HAND:
        raise ValueError(f"unsupported target: {target}")
    files = []
    server_map = {}
    for resolved in profiles:
        profile = resolved.profile
        name = profile["ref"].rsplit("/", 1)[-1]
        bodies = [_blob(release_root, record) for record in resolved.contents]
        instructions = b"\n\n".join(bodies).decode("utf-8", errors="replace")
        if target == "claude-code":
            body = _frontmatter(profile) + instructions
            files.append(PlannedFile(f"agents/{name}.md", body.encode(), profile["ref"]))
        elif target == "codex":
            body = (f'name = "{name}"\n'
                    f'description = {json.dumps(profile["identity"]["routing_description"], ensure_ascii=False)}\n'
                    f'developer_instructions = {json.dumps(instructions, ensure_ascii=False)}\n')
            files.append(PlannedFile(f"agents/{name}.toml", body.encode(), profile["ref"]))
        else:
            files.append(PlannedFile(f"profiles/{name}/SOUL.md", instructions.encode(), profile["ref"]))
            descriptor = {"schema": "oc.hermes-profile/1", "name": name,
                          "description": profile["identity"]["routing_description"]}
            files.append(PlannedFile(f"profiles/{name}/profile.json", _json(descriptor), profile["ref"]))
        for requirement, record in zip(
                [x for x in profile["requirements"]["skills"] if x.get("content_ref")],
                resolved.contents[len(profile["identity"]["instructions"]):]):
            skill = requirement.get("source_name") or requirement["ref"].rsplit("/", 1)[-1]
            prefix = "skills" if target != "hermes" else f"profiles/{name}/skills"
            files.append(PlannedFile(f"{prefix}/{skill}/SKILL.md", _blob(release_root, record),
                                     profile["ref"]))
        for server in resolved.servers:
            server_map[server["ref"]] = server
    mcp = {s["ref"].split("/")[-1]: _server_config(s) for s in server_map.values()}
    if target in ("claude-code", "codex"):
        files.append(PlannedFile(".mcp.json", _json({"mcpServers": mcp}), "distribution://mcp"))
        files.append(PlannedFile(".claude-plugin/plugin.json" if target == "claude-code"
                                 else ".codex-plugin/plugin.json",
                                 _json({"name": "one-creator", "version": release_digest[7:19],
                                        "description": "OC agent interface"}),
                                 "distribution://plugin"))
    else:
        files.append(PlannedFile("mcp.json", _json({"mcp_servers": mcp}), "distribution://mcp"))
    merged = {}
    for item in files:
        previous = merged.get(item.path)
        if previous and previous.body != item.body:
            raise ValueError(f"renderer path collision with different content: {item.path}")
        if previous:
            item = PlannedFile(item.path, item.body,
                               ",".join(sorted({*previous.owner.split(","), item.owner})),
                               item.mode)
        merged[item.path] = item
    files = tuple(merged[path] for path in sorted(merged))
    degradations = () if target == "claude-code" else (
        {"feature": "commands", "strategy": "instructions"},)
    return InstallationPlan(target, "user", release_digest,
                            tuple(p.ref for p in profiles), files,
                            tuple(server_map[k] for k in sorted(server_map)), degradations)


def _blob(root, record):
    path = root / "content" / "sha256" / record["digest"].split(":", 1)[1]
    body = path.read_bytes()
    if "sha256:" + hashlib.sha256(body).hexdigest() != record["digest"]:
        raise ValueError(f"content digest mismatch: {record['ref']}")
    return body


def _frontmatter(profile):
    return ("---\nname: " + profile["ref"].rsplit("/", 1)[-1] + "\ndescription: "
            + json.dumps(profile["identity"]["routing_description"], ensure_ascii=False)
            + "\n---\n\n")


def _server_config(server):
    endpoint = server.get("endpoint_template") or ""
    transport = (server.get("transports") or ["stdio"])[0]
    if transport in ("http", "streamable-http"):
        return {"type": "http", "url": endpoint}
    parts = endpoint.split()
    return {"command": parts[0] if parts else "", "args": parts[1:]}


def _json(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()


__all__ = ["TARGET_HAND", "render"]

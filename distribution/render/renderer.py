"""Deterministic target renderers over resolved Agent Profiles."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import yaml

from model.installation_plan import InstallationPlan, PlannedFile


DIST = Path(__file__).resolve().parents[1]
if str(DIST / "targets") not in sys.path:
    sys.path.insert(0, str(DIST / "targets"))
from loader import load as load_target  # noqa:E402

TARGET_HAND = {"claude-code": "claude-code", "codex": "codex", "hermes": "hermes"}


def render(target: str, release_root: Path, profiles, release_digest: str) -> InstallationPlan:
    descriptor = load_target(target)
    features = descriptor["features"]
    files: list[PlannedFile] = []
    server_map: dict[str, dict] = {}
    omitted: list[dict[str, str]] = []
    cc_plugins: set[str] = set()

    for resolved in profiles:
        profile = resolved.profile
        name = profile["ref"].rsplit("/", 1)[-1]
        records = list(resolved.contents)
        identity_count = len(profile["identity"]["instructions"])
        instructions = b"\n\n".join(
            _blob(release_root, record) for record in records[:identity_count]
        ).decode("utf-8", errors="replace")

        if features["profiles"] == "unsupported":
            raise ValueError(f"target {target} cannot represent required profiles")
        if target == "claude-code":
            files.append(PlannedFile(f"agents/{name}.md",
                                     (_frontmatter(profile) + instructions).encode(),
                                     profile["ref"]))
        elif target == "codex":
            role_path = f"plugins/one-creator/skills/oc-role-{name}/SKILL.md"
            files.append(PlannedFile(
                role_path, _skill_document(f"oc-role-{name}",
                                           profile["identity"]["routing_description"],
                                           instructions), profile["ref"]))
        else:
            root = f"profiles/{name}"
            files.append(PlannedFile(f"{root}/SOUL.md", instructions.encode(), profile["ref"]))
            profile_doc = {"name": name,
                           "description": profile["identity"]["routing_description"],
                           "description_auto": False}
            files.append(PlannedFile(f"{root}/profile.yaml", _yaml(profile_doc), profile["ref"]))

        skill_records = iter(records[identity_count:])
        for requirement in profile["requirements"]["skills"]:
            if not requirement.get("content_ref"):
                continue
            record = next(skill_records)
            skill = requirement.get("source_name") or requirement["ref"].rsplit("/", 1)[-1]
            if target == "hermes":
                path = f"profiles/{name}/skills/{skill}/SKILL.md"
            elif target == "codex":
                path = f"plugins/one-creator/skills/{skill}/SKILL.md"
            else:
                path = f"skills/{skill}/SKILL.md"
            files.append(PlannedFile(path, _blob(release_root, record), profile["ref"]))

        for requirement in (*resolved.resources, *resolved.plugins):
            if requirement.get("omitted"):
                omitted.append({"profile": profile["ref"], "ref": requirement["ref"],
                                "strategy": requirement.get("reason", "omitted")})
        if target == "claude-code":
            cc_plugins.update(item.get("source_name") for item in resolved.plugins
                              if not item.get("omitted") and item.get("source_name"))
        for server in resolved.servers:
            server_map[server["ref"]] = server

        if target == "hermes":
            root = f"profiles/{name}"
            profile_servers = {server["ref"].split("/")[-1]: _server_config(server)
                               for server in resolved.servers}
            config = {"agent": {"disabled_toolsets": ["kanban"]},
                      "mcp_servers": profile_servers}
            files.append(PlannedFile(f"{root}/config.overrides.yaml", _yaml(config),
                                     profile["ref"]))
            distribution = {
                "name": name, "version": _semver(release_digest),
                "description": profile["identity"]["routing_description"],
                "hermes_requires": ">=0.13.0", "author": "one-creator",
                "license": "MIT",
                "distribution_owned": ["SOUL.md", "profile.yaml", "skills"],
            }
            files.append(PlannedFile(f"{root}/distribution.yaml", _yaml(distribution),
                                     profile["ref"]))

    mcp = {server["ref"].split("/")[-1]: _server_config(server)
           for server in server_map.values()}
    if target == "claude-code":
        files.append(PlannedFile(".mcp.json", _json({"mcpServers": mcp}),
                                 "distribution://mcp"))
        files.append(PlannedFile(".claude-plugin/plugin.json",
                                 _json(_plugin_manifest(target, release_digest)),
                                 "distribution://plugin"))
        files.extend(_entrypoints("commands", "distribution://entrypoint"))
        files.extend(_claude_lifecycle())
        actions = _claude_plugin_actions(sorted(cc_plugins), descriptor.get("marketplaces") or {})
        files.append(PlannedFile("oc/native-dependencies.json", _json(actions),
                                 "distribution://dependencies"))
    elif target == "codex":
        prefix = "plugins/one-creator"
        files.append(PlannedFile(f"{prefix}/.mcp.json", _json({"mcpServers": mcp}),
                                 "distribution://mcp"))
        files.append(PlannedFile(f"{prefix}/.codex-plugin/plugin.json",
                                 _json(_plugin_manifest(target, release_digest)),
                                 "distribution://plugin"))
        for source in sorted((DIST / "entrypoints" / "specs").glob("*.md")):
            name = source.stem
            files.append(PlannedFile(
                f"{prefix}/skills/oc-command-{name}/SKILL.md",
                _skill_document(f"oc-command-{name}",
                                f"Run OC's /{name} workflow when the user asks for it.",
                                source.read_text(encoding="utf-8")),
                "distribution://entrypoint"))
        marketplace = {
            "name": descriptor["plugin"]["marketplace_name"],
            "interface": {"displayName": "One Creator"},
            "plugins": [{"name": "one-creator",
                         "source": {"source": "local", "path": "./plugins/one-creator"},
                         "policy": {"installation": "AVAILABLE",
                                    "authentication": "ON_INSTALL"},
                         "category": "Productivity"}],
        }
        files.append(PlannedFile(".agents/plugins/marketplace.json", _json(marketplace),
                                 "distribution://marketplace"))

    merged: dict[str, PlannedFile] = {}
    for item in files:
        previous = merged.get(item.path)
        if previous and previous.body != item.body:
            raise ValueError(f"renderer path collision with different content: {item.path}")
        if previous:
            item = PlannedFile(item.path, item.body,
                               ",".join(sorted({*previous.owner.split(","), item.owner})),
                               item.mode)
        merged[item.path] = item
    final_files = tuple(merged[path] for path in sorted(merged))
    degradations = tuple(omitted)
    if target == "codex":
        degradations += ({"feature": "profiles", "strategy": "skills"},
                         {"feature": "commands", "strategy": "skills"},
                         {"feature": "hooks", "strategy": "standing-instructions"})
    elif target == "hermes":
        degradations += ({"feature": "commands", "strategy": "brain-mcp"},)
    effective_digest = "sha256:" + hashlib.sha256(json.dumps({
        "input": release_digest, "target": target,
        "files": [(item.path, hashlib.sha256(item.body).hexdigest(), item.mode)
                  for item in final_files],
        "degradations": degradations,
    }, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return InstallationPlan(target, "user", effective_digest,
                            tuple(profile.ref for profile in profiles), final_files,
                            tuple(server_map[key] for key in sorted(server_map)), degradations)


def _entrypoints(prefix: str, owner: str) -> list[PlannedFile]:
    return [PlannedFile(f"{prefix}/{source.name}", source.read_bytes(), owner)
            for source in sorted((DIST / "entrypoints" / "specs").glob("*.md"))]


def _claude_lifecycle() -> list[PlannedFile]:
    out = []
    root = DIST / "lifecycle" / "claude_code"
    for source in sorted(root.rglob("*")):
        if source.is_file() and "__pycache__" not in source.parts and source.suffix != ".pyc":
            rel = source.relative_to(root).as_posix()
            out.append(PlannedFile(f"hooks/{rel}", source.read_bytes(),
                                   "distribution://lifecycle",
                                   0o755 if source.suffix in (".sh", ".py") else 0o644))
    hooks = {"hooks": {
        "SessionStart": [{"hooks": [
            {"type": "command", "command": "${CLAUDE_PLUGIN_ROOT}/hooks/session-start.sh"},
            {"type": "command", "command": "${CLAUDE_PLUGIN_ROOT}/hooks/squad-restore.sh"}]}],
        "PreToolUse": [
            {"matcher": "Agent|Task|Skill|mcp__.*", "hooks": [
                {"type": "command", "command": "${CLAUDE_PLUGIN_ROOT}/hooks/squad-gate.sh"}]},
            {"matcher": "mcp__.*__work_(next|pending|changes)", "hooks": [
                {"type": "command", "command": "${CLAUDE_PLUGIN_ROOT}/hooks/project-gate.sh"}]}]}}
    out.append(PlannedFile("hooks/hooks.json", _json(hooks), "distribution://lifecycle"))
    return out


def _claude_plugin_actions(names: list[str], marketplaces: dict) -> dict:
    adds, installs, skillkit, seen = [], [], [], set()
    for entry in names:
        namespace, plugin = entry.split("/", 1) if "/" in entry else (entry, "")
        if namespace == "official":
            if namespace not in seen:
                adds.append("anthropics/claude-plugins-official"); seen.add(namespace)
            if plugin:
                installs.append(f"{plugin}@claude-plugins-official")
            continue
        spec = marketplaces.get(namespace) or {}
        if spec.get("type") == "github":
            if namespace not in seen:
                adds.append(spec["repo"]); seen.add(namespace)
            if plugin:
                installs.append(f"{plugin}@{spec.get('name') or namespace}")
        elif spec.get("type") == "skillkit":
            skillkit.append(spec.get("repo"))
        else:
            raise ValueError(f"no Claude marketplace mapping for required plugin: {entry}")
    return {"schema": "oc.native-dependencies/1", "target": "claude-code",
            "marketplace_add": adds, "plugin_install": installs,
            "skillkit": [item for item in skillkit if item]}


def _plugin_manifest(target: str, release_digest: str) -> dict:
    manifest = {
        "name": "one-creator", "version": _semver(release_digest),
        "description": "OC's compiled Agent interface: profiles, skills, Brain MCP and workflows.",
        "author": {"name": "One Creator"}, "license": "Proprietary",
    }
    if target == "codex":
        manifest.update({
            "skills": "./skills/", "mcpServers": "./.mcp.json",
            "interface": {"displayName": "One Creator",
                          "shortDescription": "OC agent interface",
                          "longDescription": "Compiled OC roles, workflows and Brain MCP access.",
                          "developerName": "One Creator", "category": "Productivity",
                          "capabilities": ["Interactive", "Read", "Write"],
                          "defaultPrompt": [
                              "Show me what OC can do in this project.",
                              "Use OC to find the next piece of work.",
                              "Ask the OC team who should handle this task.",
                          ]},
        })
    return manifest


def _semver(release_digest: str) -> str:
    return "0.1.0+oc." + release_digest.split(":", 1)[-1][:12]


def _skill_document(name: str, description: str, body: str) -> bytes:
    desc = " ".join(description.split()).replace('"', "'")
    return (f"---\nname: {name}\ndescription: \"{desc}\"\n---\n\n{body.rstrip()}\n").encode()


def _blob(root: Path, record: dict) -> bytes:
    path = root / "content" / "sha256" / record["digest"].split(":", 1)[1]
    body = path.read_bytes()
    if "sha256:" + hashlib.sha256(body).hexdigest() != record["digest"]:
        raise ValueError(f"content digest mismatch: {record['ref']}")
    return body


def _frontmatter(profile: dict) -> str:
    return ("---\nname: " + profile["ref"].rsplit("/", 1)[-1] + "\ndescription: "
            + json.dumps(profile["identity"]["routing_description"], ensure_ascii=False)
            + "\n---\n\n")


def _server_config(server: dict) -> dict:
    endpoint = server.get("endpoint_template") or ""
    transport = (server.get("transports") or ["stdio"])[0]
    if transport in ("http", "streamable-http"):
        return {"type": "http", "url": endpoint}
    parts = endpoint.split()
    return {"command": parts[0] if parts else "", "args": parts[1:]}


def _json(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()


def _yaml(value: object) -> bytes:
    return yaml.safe_dump(value, allow_unicode=True, sort_keys=False).encode()


__all__ = ["TARGET_HAND", "render"]

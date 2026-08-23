"""Deterministic target renderers over an InstallationPlan and resolved IR."""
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


def render(plan, release_root: Path, profiles, entrypoints) -> RenderedTree:
    target = plan.target
    descriptor = load_target(target)
    files: list[RenderedFile] = []
    cc_plugins: set[str] = set()

    if target == "hermes":
        for entrypoint in entrypoints:
            files.append(RenderedFile(
                f"oc/entrypoints/oc-command-{entrypoint.name}/SKILL.md",
                _skill_document(f"oc-command-{entrypoint.name}",
                                entrypoint.discovery_description,
                                entrypoint.body),
                entrypoint.ref,
            ))

    for resolved in profiles:
        profile = resolved.profile
        name = profile["ref"].rsplit("/", 1)[-1]
        records = list(resolved.contents)
        identity_count = len(profile["identity"]["instructions"])
        instructions = b"\n\n".join(
            _blob(release_root, record) for record in records[:identity_count]
        ).decode("utf-8", errors="replace")

        if target == "claude-code":
            files.append(RenderedFile(
                f"agents/{name}.md",
                (_frontmatter(profile) + instructions).encode(),
                profile["ref"],
            ))
        elif target == "codex":
            role_path = f"plugins/one-creator/skills/oc-role-{name}/SKILL.md"
            files.append(RenderedFile(
                role_path,
                _skill_document(f"oc-role-{name}",
                                profile["identity"]["discovery_description"],
                                instructions),
                profile["ref"],
            ))
        else:
            root = f"profiles/{name}"
            files.append(RenderedFile(f"{root}/SOUL.md", instructions.encode(), profile["ref"]))
            profile_doc = {
                "name": name,
                "description": profile["identity"]["discovery_description"],
                "description_auto": False,
            }
            files.append(RenderedFile(f"{root}/profile.yaml", _yaml(profile_doc), profile["ref"]))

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
            files.append(RenderedFile(path, _blob(release_root, record), profile["ref"]))

        if target == "claude-code":
            cc_plugins.update(item.get("source_name") for item in resolved.plugins
                              if not item.get("omitted") and item.get("source_name"))

        if target == "hermes":
            root = f"profiles/{name}"
            profile_servers = {
                server["ref"].split("/")[-1]: _hermes_server_config(
                    server, plan, profile["ref"])
                for server in resolved.servers
            }
            config = {"agent": {"disabled_toolsets": ["kanban"]},
                      "skills": {"external_dirs": ["../../oc/entrypoints"]},
                      "mcp_servers": profile_servers}
            files.append(RenderedFile(f"{root}/config.overrides.yaml", _yaml(config),
                                      profile["ref"]))
            distribution = {
                "name": name,
                "version": _semver(plan.release_digest),
                "description": profile["identity"]["discovery_description"],
                "hermes_requires": ">=0.13.0",
                "author": "one-creator",
                "license": "MIT",
                "distribution_owned": ["SOUL.md", "profile.yaml", "skills"],
            }
            files.append(RenderedFile(f"{root}/distribution.yaml", _yaml(distribution),
                                      profile["ref"]))

    server_map = {server["ref"]: server for server in plan.mcp_registrations}
    mcp = {server["ref"].split("/")[-1]: _server_config(server)
           for server in server_map.values()}
    if target == "claude-code":
        files.append(RenderedFile(".mcp.json", _json({"mcpServers": mcp}),
                                  "distribution://mcp"))
        files.append(RenderedFile(".claude-plugin/plugin.json",
                                  _json(_plugin_manifest(target, plan.release_digest)),
                                  "distribution://plugin"))
        for entrypoint in entrypoints:
            files.append(RenderedFile(
                f"commands/{entrypoint.name}.md", _command_document(entrypoint),
                entrypoint.ref,
            ))
        files.extend(_claude_lifecycle())
        actions = _claude_plugin_actions(sorted(cc_plugins), descriptor.get("marketplaces") or {})
        files.append(RenderedFile("oc/native-dependencies.json", _json(actions),
                                  "distribution://dependencies"))
        plan_path = "oc/installation-plan.json"
    elif target == "codex":
        prefix = "plugins/one-creator"
        codex_mcp = {server["ref"].split("/")[-1]: _codex_server_config(server, plan)
                     for server in server_map.values()}
        files.append(RenderedFile(f"{prefix}/.mcp.json", _json({"mcp_servers": codex_mcp}),
                                  "distribution://mcp"))
        files.append(RenderedFile(f"{prefix}/.codex-plugin/plugin.json",
                                  _json(_plugin_manifest(target, plan.release_digest)),
                                  "distribution://plugin"))
        for entrypoint in entrypoints:
            files.append(RenderedFile(
                f"{prefix}/skills/oc-command-{entrypoint.name}/SKILL.md",
                _skill_document(f"oc-command-{entrypoint.name}",
                                entrypoint.discovery_description,
                                entrypoint.body),
                entrypoint.ref,
            ))
        files.extend(_codex_lifecycle(prefix))
        marketplace = {
            "name": descriptor["plugin"]["marketplace_name"],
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
    else:
        plan_path = "oc/installation-plan.json"

    files.append(RenderedFile(plan_path, _json(plan.to_dict()), "distribution://plan"))
    final_files = _merge(files)
    effective_digest = "sha256:" + hashlib.sha256(json.dumps({
        "plan": plan.release_digest,
        "files": [(item.path, hashlib.sha256(item.body).hexdigest(), item.mode)
                  for item in final_files],
    }, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return RenderedTree(
        target=target,
        scope=plan.scope,
        plan_digest=plan.release_digest,
        release_digest=effective_digest,
        profiles=plan.profiles,
        entrypoints=plan.entrypoints,
        files=final_files,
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
            item = RenderedFile(
                item.path, item.body,
                ",".join(sorted({*previous.owner.split(","), item.owner})),
                item.mode,
            )
        merged[item.path] = item
    return tuple(merged[path] for path in sorted(merged))


def _command_document(entrypoint) -> bytes:
    native = {"description": entrypoint.discovery_description}
    if entrypoint.argument_hint:
        native["argument-hint"] = entrypoint.argument_hint
    return ("---\n" + yaml.safe_dump(native, allow_unicode=True, sort_keys=False).rstrip()
            + "\n---\n\n" + entrypoint.body.lstrip()).encode()


def _claude_lifecycle() -> list[RenderedFile]:
    out = []
    policy_root = DIST / "lifecycle" / "policy"
    for source in sorted(policy_root.glob("*.py")):
        out.append(RenderedFile(f"hooks/lib/{source.name}", source.read_bytes(),
                                "distribution://lifecycle-policy", 0o755))
    root = DIST / "lifecycle" / "claude_code"
    for source in sorted(root.rglob("*")):
        if source.is_file() and "__pycache__" not in source.parts and source.suffix != ".pyc":
            rel = source.relative_to(root).as_posix()
            out.append(RenderedFile(f"hooks/{rel}", source.read_bytes(),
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
    out.append(RenderedFile("hooks/hooks.json", _json(hooks), "distribution://lifecycle"))
    return out


def _codex_lifecycle(prefix: str) -> list[RenderedFile]:
    """Render the Codex plugin-hook adapter over the shared lifecycle policy."""
    out = []
    policy_root = DIST / "lifecycle" / "policy"
    for name in ("oc_project.py", "project_context.py"):
        source = policy_root / name
        out.append(RenderedFile(f"{prefix}/hooks/lib/{name}", source.read_bytes(),
                                "distribution://lifecycle-policy", 0o755))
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


def _claude_plugin_actions(names: list[str], marketplaces: dict) -> dict:
    adds, installs, skillkit, seen = [], [], [], set()
    for entry in names:
        namespace, plugin = entry.split("/", 1) if "/" in entry else (entry, "")
        if namespace == "official":
            if namespace not in seen:
                adds.append("anthropics/claude-plugins-official")
                seen.add(namespace)
            if plugin:
                installs.append(f"{plugin}@claude-plugins-official")
            continue
        spec = marketplaces.get(namespace) or {}
        if spec.get("type") == "github":
            if namespace not in seen:
                adds.append(spec["repo"])
                seen.add(namespace)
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
        "name": "one-creator",
        "version": _semver(release_digest),
        "description": "OC's compiled Agent interface: profiles, skills, OC App MCP and workflows.",
        "author": {"name": "One Creator"},
        "license": "Proprietary",
    }
    if target == "codex":
        manifest.update({
            "skills": "./skills/", "mcpServers": "./.mcp.json",
            "hooks": "./hooks/hooks.json",
            "interface": {"displayName": "One Creator",
                          "shortDescription": "OC agent interface",
                          "longDescription": "Compiled OC roles, workflows and OC App MCP access.",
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
            + json.dumps(profile["identity"]["discovery_description"], ensure_ascii=False)
            + "\n---\n\n")


def _server_config(server: dict) -> dict:
    endpoint = _transport_endpoint(server)
    transport = (server.get("transports") or ["stdio"])[0]
    if transport in ("http", "streamable-http"):
        config = {"type": "http", "url": endpoint}
        if server["ref"] == "mcp-server://oc-app":
            # Claude Code and Hermes both expand environment references in
            # HTTP headers. Keep the secret out of the release while making
            # authenticated Contexture transport part of the adapter contract.
            config["headers"] = {"Authorization": "Bearer ${OC_TOKEN}"}
        return config
    parts = endpoint.split()
    return {"command": parts[0] if parts else "", "args": parts[1:]}


def _codex_server_config(server: dict, plan) -> dict:
    """Render Codex MCP config plus its bounded initial entrypoint view.

    Codex supports a native static ``enabled_tools`` allowlist, but does not yet
    expose a verified same-session refresh event when a Skill is selected.  We
    therefore restrict OC App's initial view to the base entrypoint dependencies
    and report session refresh as unsupported in target conformance.
    """
    endpoint = _transport_endpoint(server)
    transport = (server.get("transports") or ["stdio"])[0]
    if transport in ("http", "streamable-http"):
        config = {"url": endpoint}
    else:
        parts = endpoint.split()
        config = {"command": parts[0] if parts else "", "args": parts[1:]}
    if server["ref"] == "mcp-server://oc-app":
        # Codex owns the token-to-header mapping natively; the release carries
        # only the environment variable name, never its value.
        config["bearer_token_env_var"] = "OC_TOKEN"
        include = sorted({wire_name
                          for item in plan.operation_filters
                          if item["view"].startswith("entrypoint://")
                          and item["server"] == server["ref"]
                          for wire_name in item["wire_names"]})
        config["enabled_tools"] = include
    return config


def _transport_endpoint(server: dict) -> str:
    """Turn a declared application base into the target's concrete MCP URL."""
    endpoint = server.get("endpoint_template") or ""
    if server["ref"] == "mcp-server://oc-app":
        return endpoint.rstrip("/") + "/mcp"
    return endpoint


def _hermes_server_config(server: dict, plan, profile_ref: str) -> dict:
    """Compile a logical view to Hermes' native per-profile ``tools.include``.

    Hermes has no slash-command body-load event, so the initial OC App view is the
    union of the ten short entrypoint dependencies plus the selected Profile's
    own requirements.  That widening is named by the target's session-refresh
    emulation receipt; third-party connectors with an explicit Team allow-list
    remain exact, while connectors declared allow-all remain unfiltered.
    """
    config = _server_config(server)
    server_ref = server["ref"]
    selected = next((item for item in plan.operation_filters
                     if item["view"] == profile_ref and item["server"] == server_ref),
                    None)
    if selected and selected["mode"] == "all":
        return config
    include = set((selected or {}).get("wire_names") or ())
    if server_ref == "mcp-server://oc-app":
        for item in plan.operation_filters:
            if item["view"].startswith("entrypoint://") and item["server"] == server_ref:
                include.update(item["wire_names"])
    config["tools"] = {"include": sorted(include)}
    return config


def _json(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()


def _yaml(value: object) -> bytes:
    return yaml.safe_dump(value, allow_unicode=True, sort_keys=False).encode()


__all__ = ["TARGET_HAND", "render"]

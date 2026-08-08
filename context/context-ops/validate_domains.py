#!/usr/bin/env python3
"""Domain Manifest 校验门。

`domain.yaml` 是一级资源协议事实源。这个脚本只做静态、无服务依赖的检查:
路径存在、owner 唯一、已实现 URI 能在 provider/registry 找到、mutation/manager/command
能追到现有实现。
"""

from __future__ import annotations

import glob
import importlib.util
import json
import os
import shlex
import sys
from pathlib import Path

import yaml


HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))
from capability import api as capability_api  # noqa: E402

SCHEMA = REPO / "context" / "core" / "domain-manifest.schema.json"
# ADR 0100 ⑨ / brief §4.1 前置 B:memory 与 execution 是 carriers[] 的落点,
# 协议 §1.2 早已判它们「终态需要自己的 manifest」,本轮补齐(只描述现状,不改行为)。
DOMAIN_DIRS = ("team", "project", "goal", "infra", "context", "workitem",
               "memory", "execution")
HUMAN_CONFIRMATION_MARKERS = ("明确点头", "显式点头", "用户点头", "用户确认", "确认?")
APPROVAL_CONTEXT_MARKERS = ("approval_prepare", "approval_ref", "approval_choice", "approval_source")


def _load_yaml(path: Path):
    with path.open(encoding="utf-8") as stream:
        return yaml.safe_load(stream) or {}


def _load_json(path: Path):
    with path.open(encoding="utf-8") as stream:
        return json.load(stream)


def _schema_registry():
    """把 context/core/ 下的 *.schema.json 按 `$id` 就地登记,供 manifest 的 $ref 解析。

    manifest schema 用 `$ref` 引 `carrier.schema.json`(ADR 0100 ⑨:条目 schema 的单一
    真相源在 context/,不在 manifest 里复制一份)。没有这张 registry,`$ref` 会被当成
    **网络地址**去抓 —— CI 上表现为超时或静默放行,两种都比红更糟。
    """
    from referencing import Registry, Resource            # noqa: PLC0415

    resources = []
    for path in sorted(SCHEMA.parent.glob("*.schema.json")):
        document = _load_json(path)
        identifier = document.get("$id")
        if identifier:
            resources.append((identifier, Resource.from_contents(document)))
    return Registry().with_resources(resources)


def _schema_errors(path: Path, document: dict) -> list[str]:
    try:
        import jsonschema
    except ImportError:
        missing = [k for k in ("schema_version", "domain", "truth", "resources",
                               "mutations", "ops", "manager", "commands", "disclosure")
                   if k not in document]
        return ["schema fallback missing key: %s" % key for key in missing]

    schema = _load_json(SCHEMA)
    validator = jsonschema.Draft202012Validator(schema, registry=_schema_registry())
    out = []
    for error in sorted(validator.iter_errors(document), key=lambda item: list(item.path)):
        location = ".".join(str(part) for part in error.path) or "<root>"
        out.append("%s schema %s: %s" % (_rel(path), location, error.message))
    return out


def _rel(path: Path) -> str:
    try:
        return str(path.relative_to(REPO))
    except ValueError:
        return str(path)


def _path_exists(spec: str) -> bool:
    if not spec or spec.startswith("$"):
        return True
    text = spec.split(":", 1)[0] if ":" in spec and "/" in spec.split(":", 1)[0] else spec
    path = REPO / text
    if "*" in text:
        return bool(glob.glob(str(path)))
    return path.exists()


def _command_paths(command: str) -> list[str]:
    try:
        parts = shlex.split(command)
    except ValueError:
        parts = command.split()
    found = []
    for part in parts:
        if part.startswith("-") or part.startswith("$"):
            continue
        if "/" in part or part.endswith((".py", ".sh", ".yaml", ".json")):
            found.append(part)
    return found


def _load_team_catalogs() -> tuple[set[str], set[str], dict[str, dict]]:
    roster = _load_yaml(REPO / "team" / "core" / "roster.yaml")
    resources = capability_api.load(REPO)
    roles = {str(item.get("name")) for item in (roster.get("roles") or []) if item.get("name")}
    commands = set()
    command_resources = {}
    skills = set()
    for item in resources.get("resources") or []:
        labels = item.get("labels") or {}
        name = item.get("name")
        if labels.get("kind") == "command" and name:
            commands.add(str(name))
            command_resources[str(name)] = item
        if labels.get("kind") == "skill" and name:
            skills.add(str(name))
    return roles, commands | skills, command_resources


def _command_frontmatter(name: str) -> dict:
    path = REPO / "team" / "core" / "commands" / ("%s.md" % name)
    if not path.exists():
        return {}
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        return {}
    end = text.find("\n---", 4)
    if end < 0:
        return {}
    try:
        return yaml.safe_load(text[4:end]) or {}
    except yaml.YAMLError:
        return {}


def _command_body(name: str) -> str:
    path = REPO / "team" / "core" / "commands" / ("%s.md" % name)
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8")


def _provider_templates(provider: str) -> set[str]:
    path = REPO / provider
    if not path.exists():
        return set()
    brain = str(REPO / "brain-mcp")
    if brain not in sys.path:
        sys.path.insert(0, brain)
    try:
        import _paths  # noqa: F401
    except Exception:
        pass
    module_name = "oc_domain_manifest_%s" % provider.replace("/", "_").replace(".", "_")
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        return set()
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except Exception as exc:  # noqa: BLE001 - provider import errors are contract failures
        raise RuntimeError("%s import failed: %s" % (provider, exc)) from exc
    if not hasattr(module, "templates"):
        return set()
    return {str(item.get("uriTemplate")) for item in (module.templates() or [])
            if item.get("uriTemplate")}


def _context_templates() -> set[str]:
    root = str(REPO)
    if root not in sys.path:
        sys.path.insert(0, root)
    from context import api  # noqa: PLC0415
    return {str(item.get("uriTemplate")) for item in api.resource_templates()
            if item.get("uriTemplate")}


def _declared_function(path_spec: str, name: str) -> bool:
    if path_spec.startswith("$"):
        return True
    path = REPO / path_spec
    if not path.exists() or not path.is_file():
        return False
    text = path.read_text(encoding="utf-8")
    return name in text


def _validate_one(path: Path, document: dict, roles: set[str], capability_names: set[str],
                  command_resources: dict[str, dict],
                  context_templates: set[str]) -> list[str]:
    errors: list[str] = []
    domain = document.get("domain") or _rel(path)

    truth = document.get("truth") or {}
    if truth.get("owner") != document.get("domain"):
        errors.append("%s: truth.owner must equal domain" % _rel(path))
    for entry in truth.get("paths") or []:
        if not _path_exists(str(entry)):
            errors.append("%s: truth path does not exist: %s" % (_rel(path), entry))
    boundary = truth.get("public_read_boundary")
    if boundary and not _path_exists(str(boundary)):
        errors.append("%s: public_read_boundary does not exist: %s" % (_rel(path), boundary))

    resources = document.get("resources") or {}
    provider_templates = set(context_templates if domain == "context" else ())
    for provider in resources.get("providers") or []:
        if not _path_exists(str(provider)):
            errors.append("%s: provider does not exist: %s" % (_rel(path), provider))
            continue
        try:
            provider_templates |= _provider_templates(str(provider))
        except RuntimeError as exc:
            errors.append("%s: %s" % (_rel(path), exc))
    for binding in resources.get("api_bindings") or []:
        if not _path_exists(str(binding)):
            errors.append("%s: api binding does not exist: %s" % (_rel(path), binding))
    for item in resources.get("read") or []:
        if item.get("status") == "implemented" and item.get("uriTemplate") not in provider_templates:
            errors.append("%s: implemented uriTemplate not provided: %s"
                          % (_rel(path), item.get("uriTemplate")))

    for mutation in document.get("mutations") or []:
        if not mutation.get("writes"):
            errors.append("%s: mutation %s missing writes" % (_rel(path), mutation.get("name")))
        if not mutation.get("approval"):
            errors.append("%s: mutation %s missing approval" % (_rel(path), mutation.get("name")))
        impl = mutation.get("implemented_by")
        if mutation.get("status", "implemented") == "implemented":
            if not impl or not _path_exists(str(impl)):
                errors.append("%s: mutation %s implemented_by does not exist: %s"
                              % (_rel(path), mutation.get("name"), impl))
            elif not _declared_function(str(impl), str(mutation.get("name"))):
                errors.append("%s: mutation %s not traceable in %s"
                              % (_rel(path), mutation.get("name"), impl))
        for command in mutation.get("validate_after") or []:
            for target in _command_paths(str(command)):
                if not _path_exists(target):
                    errors.append("%s: mutation %s validate_after path does not exist: %s"
                                  % (_rel(path), mutation.get("name"), target))
    mutation_approvals = {
        item.get("name"): item.get("approval")
        for item in document.get("mutations") or []
    }

    for group, commands in (document.get("ops") or {}).items():
        for command in commands or []:
            for target in _command_paths(str(command)):
                if not _path_exists(target):
                    errors.append("%s: ops.%s path does not exist: %s"
                                  % (_rel(path), group, target))

    manager = document.get("manager") or {}
    if manager.get("status") == "implemented":
        profile = manager.get("profile")
        if profile not in roles:
            errors.append("%s: implemented manager profile missing from roster: %s"
                          % (_rel(path), profile))
        for skill in manager.get("skills") or []:
            if skill not in capability_names:
                errors.append("%s: implemented manager skill missing from resources: %s"
                              % (_rel(path), skill))

    for command in document.get("commands") or []:
        name = command.get("name")
        if command.get("status") == "implemented":
            resource = command_resources.get(name)
            command_path = REPO / "team" / "core" / "commands" / ("%s.md" % name)
            if name not in capability_names or not resource:
                errors.append("%s: command missing from capability catalog: %s" % (_rel(path), name))
            if not command_path.exists():
                errors.append("%s: command file missing: %s" % (_rel(path), name))
                continue
            frontmatter = _command_frontmatter(str(name))
            if not frontmatter:
                errors.append("%s: command frontmatter missing/invalid: %s" % (_rel(path), name))
                continue
            hint = ((resource or {}).get("command") or {}).get("argument-hint")
            if not hint:
                errors.append("%s: command resource missing argument-hint: %s"
                              % (_rel(path), name))
            elif frontmatter.get("argument-hint") != hint:
                errors.append("%s: command argument-hint drift for %s"
                              % (_rel(path), name))
            labels = (resource or {}).get("labels") or {}
            if labels.get("kind") != "command" or labels.get("tier") != 0:
                errors.append("%s: command resource must be kind=command,tier=0: %s"
                              % (_rel(path), name))
            tools = ((document.get("disclosure") or {}).get("l3") or {}).get("tools") or []
            guarded_tools = [tool for tool in tools
                             if mutation_approvals.get(tool) == "explicit-human-confirmation"]
            if guarded_tools:
                body = _command_body(str(name))
                if not any(marker in body for marker in HUMAN_CONFIRMATION_MARKERS):
                    errors.append("%s: command %s exposes explicit-human-confirmation mutation "
                                  "without confirmation marker: %s"
                                  % (_rel(path), name, ",".join(sorted(guarded_tools))))
                if not all(marker in body for marker in APPROVAL_CONTEXT_MARKERS):
                    errors.append("%s: command %s exposes explicit-human-confirmation mutation "
                                  "without approval context markers: %s"
                                  % (_rel(path), name, ",".join(sorted(guarded_tools))))
                prepare_marker = 'approval_prepare(source="command:/%s"' % name
                if prepare_marker not in body:
                    errors.append("%s: command %s exposes explicit-human-confirmation mutation "
                                  "without command-scoped approval_prepare source: %s"
                                  % (_rel(path), name, prepare_marker))

    return errors


def validate() -> list[str]:
    errors: list[str] = []
    roles, capability_names, command_resources = _load_team_catalogs()
    context_templates = _context_templates()
    manifests = []

    for domain in DOMAIN_DIRS:
        path = REPO / domain / "domain.yaml"
        if not path.exists():
            errors.append("%s/domain.yaml missing" % domain)
            continue
        document = _load_yaml(path)
        errors.extend(_schema_errors(path, document))
        if isinstance(document, dict):
            manifests.append((path, document))

    domains = [doc.get("domain") for _, doc in manifests]
    owners = [(doc.get("truth") or {}).get("owner") for _, doc in manifests]
    for value, label in ((domains, "domain"), (owners, "truth.owner")):
        seen = set()
        for item in value:
            if item in seen:
                errors.append("%s is not unique: %s" % (label, item))
            seen.add(item)

    for path, document in manifests:
        errors.extend(_validate_one(path, document, roles, capability_names,
                                    command_resources, context_templates))
    return errors


def main() -> int:
    errors = validate()
    if errors:
        print("✗ Domain Manifest 校验失败:")
        for error in errors:
            print("   -", error)
        return 1
    print("✓ Domain Manifest 通过校验")
    print("  · domains:%s" % " ".join(DOMAIN_DIRS))
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Selftest for Domain Resource Protocol manifests.

This is P1 of docs/design/domain-resource-protocol.md: add manifests that
describe current behavior and make drift visible. It intentionally does not
generate registries or change runtime behavior.
"""
from __future__ import annotations

import glob
import os
import re
import sys

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
BRAIN = os.path.dirname(HERE)
REPO = os.path.dirname(BRAIN)

EXPECTED = {"team", "project", "goal", "infra", "context", "workitem"}
REQUIRED_MUTATION_FIELDS = {
    "name", "kind", "writes", "approval", "implemented_by", "validate_after"}
PLATFORM_COMMANDS = {"ask", "do", "next", "result", "learn", "brain"}
KNOWN_UNMANIFESTED_RESOURCE_TEMPLATES = {
    "board://{project}/mine",     # Execution/Hermes resource family manifest is P2 residue.
    "notebook://{path}",          # Notebook manifest decision is still open in the design doc.
}

ok = []


def check(desc, cond, got=None):
    ok.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + desc + ("" if cond or got is None else f" — {got!r}"))


def load_yaml(path):
    with open(path, encoding="utf-8") as stream:
        return yaml.safe_load(stream) or {}


def manifests():
    out = {}
    for path in glob.glob(os.path.join(REPO, "*", "domain.yaml")):
        name = os.path.basename(os.path.dirname(path))
        out[name] = (path, load_yaml(path))
    return out


def local_path(value):
    text = str(value or "")
    if text.startswith("$") or text.startswith("~") or "://" in text:
        return None
    if ":" in text:
        text = text.split(":", 1)[0]
    return os.path.join(REPO, text)


def existing_matches(pattern):
    path = local_path(pattern)
    if not path:
        return True
    if glob.has_magic(path):
        return bool(glob.glob(path))
    return os.path.exists(path)


def command_target_exists(command):
    parts = str(command or "").split()
    if not parts:
        return False
    if parts[0] in {"python3", "python", "bash", "sh"} and len(parts) >= 2:
        target = local_path(parts[1])
        return bool(target and os.path.exists(target))
    target = local_path(parts[0])
    return bool(target and os.path.exists(target))


def source_contains_uri(uri, providers):
    candidates = list(providers) + [
        "brain-mcp/app/context_resources_api.py",
        "brain-mcp/app/team_resources_api.py",
        "brain-mcp/app/project_resources_api.py",
        "brain-mcp/app/goal_resources_api.py",
        "brain-mcp/app/board_resources_api.py",
        "brain-mcp/app/notebook_resources_api.py",
        "context/core/context-registry.yaml",
    ]
    for provider in candidates:
        path = local_path(provider)
        if path and os.path.isfile(path):
            text = open(path, encoding="utf-8", errors="replace").read()
            if uri in text:
                return True
    return False


def context_index_templates():
    sys.path.insert(0, BRAIN)
    import _paths  # noqa: F401,PLC0415
    import board_resources  # noqa: PLC0415
    import context_resources_api  # noqa: PLC0415
    import goal_resources  # noqa: PLC0415
    import notebook_resources  # noqa: PLC0415
    import project_resources  # noqa: PLC0415
    import team_resources  # noqa: PLC0415

    modules = (team_resources, project_resources, goal_resources,
               board_resources, notebook_resources)
    return {item["uriTemplate"] for item in context_resources_api._resource_templates(modules)}


def roster_profiles():
    path = os.path.join(REPO, "team", "core", "roster.yaml")
    doc = load_yaml(path)
    return {row.get("name") for row in doc.get("roles") or [] if row.get("name")}


def team_resource_entries(kind=None):
    path = os.path.join(REPO, "capability", "core", "catalog.yaml")
    doc = load_yaml(path)
    out = []
    for entry in doc.get("resources") or []:
        labels = entry.get("labels") or {}
        if kind is None or labels.get("kind") == kind:
            out.append(entry)
    return out


def server_resource_api_modules():
    path = os.path.join(BRAIN, "server.py")
    text = open(path, encoding="utf-8", errors="replace").read()
    return sorted(set(re.findall(r"_register_mcp_resources\(\s*([a-z_]+_resources_api)\b", text)))


def catalog_manager_profiles(status=None, task=None):
    path = os.path.join(REPO, "capability", ".gen", "domain-catalog.json")
    doc = load_yaml(path)
    profiles = []
    for entry in ((doc.get("capability_catalog") or {}).get("manager_profiles") or []):
        if status is not None and entry.get("status") != status:
            continue
        if task is not None and task not in set(entry.get("tasks") or []):
            continue
        profiles.append(entry.get("profile"))
    return {name for name in profiles if name}


found = manifests()
check("每个一级 resource family 有且只有一份 domain.yaml",
      set(found) == EXPECTED, sorted(set(found) ^ EXPECTED))

profiles = roster_profiles()
index_templates = context_index_templates()

truth_owners = {}
bad_truth = []
bad_refs = []
bad_resources = []
bad_mutations = []
bad_ops = []
bad_managers = []
bad_disclosure = []
all_resource_templates = set()
all_resource_uris = set()
all_tools = set()
all_commands = set()
manager_skills = set()

for domain, (_path, manifest) in sorted(found.items()):
    prefix = f"{domain}:"
    check(f"{prefix} schema_version=1 且 domain 与目录名一致",
          manifest.get("schema_version") == 1 and manifest.get("domain") == domain,
          {"schema_version": manifest.get("schema_version"), "domain": manifest.get("domain")})

    truth = manifest.get("truth") or {}
    owner = truth.get("owner")
    truth_owners.setdefault(owner, []).append(domain)
    for field in ("kind", "owner", "paths", "public_read_boundary"):
        if not truth.get(field):
            bad_truth.append(f"{domain}:truth.{field}")
    for item in truth.get("paths") or []:
        if not existing_matches(item):
            bad_truth.append(f"{domain}:truth path missing:{item}")
    boundary = truth.get("public_read_boundary")
    if boundary and not existing_matches(boundary):
        bad_truth.append(f"{domain}:public_read_boundary missing:{boundary}")

    schemes = (manifest.get("refs") or {}).get("schemes") or []
    if not schemes or len(set(schemes)) != len(schemes):
        bad_refs.append(f"{domain}:refs.schemes")

    resources = manifest.get("resources") or {}
    providers = resources.get("providers") or []
    for provider in providers:
        if not existing_matches(provider):
            bad_resources.append(f"{domain}:provider missing:{provider}")
    for entry in resources.get("read") or []:
        uri = entry.get("uriTemplate") or entry.get("uri")
        if not uri:
            bad_resources.append(f"{domain}:resource missing uri")
            continue
        if entry.get("status") == "planned":
            if not entry.get("note"):
                bad_resources.append(f"{domain}:planned resource lacks note:{uri}")
            continue
        if not source_contains_uri(uri, providers):
            bad_resources.append(f"{domain}:resource not implemented:{uri}")
        if entry.get("uriTemplate") and entry["uriTemplate"] not in index_templates:
            bad_resources.append(f"{domain}:template absent from context://index:{uri}")
        if entry.get("uriTemplate"):
            all_resource_templates.add(entry["uriTemplate"])
        if entry.get("uri"):
            all_resource_uris.add(entry["uri"])

    for mutation in manifest.get("mutations") or []:
        if mutation.get("name"):
            all_tools.add(mutation["name"])
        missing = sorted(REQUIRED_MUTATION_FIELDS - set(mutation))
        if missing:
            bad_mutations.append(f"{domain}:{mutation.get('name')} missing {missing}")
            continue
        impl = mutation.get("implemented_by")
        if not existing_matches(impl):
            bad_mutations.append(f"{domain}:{mutation.get('name')} implemented_by missing:{impl}")
        for write in mutation.get("writes") or []:
            if write.startswith("$") or write == "hermes-kanban":
                continue
            if not existing_matches(write):
                bad_mutations.append(f"{domain}:{mutation.get('name')} write target missing:{write}")
        for command in mutation.get("validate_after") or []:
            if not command_target_exists(command):
                bad_mutations.append(f"{domain}:{mutation.get('name')} validator missing:{command}")

    for section in ("validate", "checkup", "materialize"):
        for command in (manifest.get("ops") or {}).get(section) or []:
            if not command_target_exists(command):
                bad_ops.append(f"{domain}:ops.{section} missing:{command}")

    manager = manifest.get("manager") or {}
    if manager:
        status = manager.get("status", "implemented")
        profile = manager.get("profile")
        if status == "planned":
            if not profile or not manager.get("note"):
                bad_managers.append(f"{domain}:planned manager needs profile+note")
        elif profile not in profiles:
            bad_managers.append(f"{domain}:manager profile missing from roster:{profile}")
        for skill in manager.get("skills") or []:
            manager_skills.add(skill)

    disclosure = manifest.get("disclosure") or {}
    all_tools.update((disclosure.get("l3") or {}).get("tools") or [])
    all_commands.update(command.get("name") for command in manifest.get("commands") or []
                        if command.get("name"))
    d_resources = set((disclosure.get("l2") or {}).get("resources") or [])
    manifest_resources = {
        item.get("uriTemplate") or item.get("uri")
        for item in resources.get("read") or []
        if item.get("uriTemplate") or item.get("uri")
    }
    if d_resources != manifest_resources:
        bad_disclosure.append(f"{domain}:disclosure.l2 resources drift")

non_unique_owners = {owner: domains for owner, domains in truth_owners.items()
                     if not owner or len(domains) != 1}
check("truth.owner 每个 manifest 唯一且不缺", not non_unique_owners, non_unique_owners)
check("truth paths / public read boundary 都可追溯", not bad_truth, bad_truth)
check("refs.schemes 非空且不重复", not bad_refs, bad_refs)
check("resource provider 与 uriTemplate 可追溯到实现/context://index",
      not bad_resources, bad_resources)
check("mutation contract 写明 writes/approval/implemented_by/validate_after 且路径存在",
      not bad_mutations, bad_mutations)
check("ops.validate/checkup/materialize 指向现有工具", not bad_ops, bad_ops)
check("implemented manager profile 在 roster 中; planned manager 必须显式标 planned+note",
      not bad_managers, bad_managers)
check("disclosure.l2 与 resources.read 逐条一致", not bad_disclosure, bad_disclosure)

server = open(os.path.join(BRAIN, "server.py"), encoding="utf-8", errors="replace").read()
check("P1 不改运行注册:server.py 仍是手写 residual,留给 P2/P3 校验/生成",
      "extra_resource_modules=" in server)

# ── P2: reverse-check current handwritten catalogs against manifests ───────
bad_command_registry = []
command_entries = {entry.get("name"): entry for entry in team_resource_entries("command")}
for name in sorted(command_entries):
    if not os.path.isfile(os.path.join(REPO, "team", "core", "commands", f"{name}.md")):
        bad_command_registry.append(f"command resource missing markdown:{name}")
for name in sorted(all_commands):
    if name not in command_entries:
        bad_command_registry.append(f"manifest command absent from capability catalog:{name}")
for name in sorted(set(command_entries) - all_commands - PLATFORM_COMMANDS):
    bad_command_registry.append(f"command lacks manifest or platform/global classification:{name}")
check("P2 command registry:domain commands trace to manifest; platform commands explicit",
      not bad_command_registry, bad_command_registry)

skill_entries = {entry.get("name") for entry in team_resource_entries("skill")}
missing_manager_skills = sorted(skill for skill in manager_skills if skill not in skill_entries)
check("P2 manager.skills point at capability/core/catalog.yaml skill entries",
      not missing_manager_skills, missing_manager_skills)

untraced_templates = sorted(index_templates - all_resource_templates -
                            KNOWN_UNMANIFESTED_RESOURCE_TEMPLATES)
check("P2 context://index templates trace to manifests or explicit residual list",
      not untraced_templates, untraced_templates)
check("P2 explicit resource residuals stay visible(board/notebook not silently accepted)",
      KNOWN_UNMANIFESTED_RESOURCE_TEMPLATES <= index_templates,
      sorted(KNOWN_UNMANIFESTED_RESOURCE_TEMPLATES - index_templates))

bad_server_resources = []
for module in server_resource_api_modules():
    path = os.path.join(BRAIN, "app", module + ".py")
    if not os.path.isfile(path):
        bad_server_resources.append(f"server registers missing resource API:{module}")
        continue
    text = open(path, encoding="utf-8", errors="replace").read()
    for uri in re.findall(r'@mcp\.resource\("([^"]+)"\)', text):
        if (uri not in all_resource_templates
                and uri not in all_resource_uris
                and uri not in KNOWN_UNMANIFESTED_RESOURCE_TEMPLATES):
            bad_server_resources.append(f"{module}:{uri}")
check("P2 server.py resource registrations trace to manifest or explicit residual list",
      not bad_server_resources, bad_server_resources)

sys.path.insert(0, BRAIN)
import _paths  # noqa: E402,F401
import profile_ask  # noqa: E402

implemented_managers = catalog_manager_profiles("implemented", task="manage")
check("P3 profile_ask MANAGEMENT_PROFILES comes from implemented manifest managers with manage task",
      set(profile_ask.MANAGEMENT_PROFILES) == implemented_managers,
      {"profile_ask": sorted(profile_ask.MANAGEMENT_PROFILES),
       "catalog": sorted(implemented_managers)})

print(f"\ndomain manifest selftest: {sum(ok)} 过 · {len(ok) - sum(ok)} 败")
sys.exit(0 if all(ok) else 1)

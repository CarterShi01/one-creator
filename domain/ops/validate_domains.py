#!/usr/bin/env python3
"""Domain manifest validation gate.

`domain.yaml` is the source of truth for the first-class resource protocol. This
script does static checks only, with no service dependency: paths exist, owners
are unique, implemented URIs are findable in the provider registry, and every
mutation/manager/command traces to a real implementation.
"""

from __future__ import annotations

import ast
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
sys.path.insert(0, str(REPO / "team" / "materialize" / "model"))
import catalog_api as capability_api  # noqa: E402
from domain.operation import WRITE_KINDS as _WRITE_KINDS  # noqa: E402

SCHEMA = REPO / "domain" / "core" / "domain-manifest.schema.json"
# The first-class citizens. Criterion: an as-code declaration source (`core/`),
# its own manager, and its own `*-ops/`. `memory` and `execution` are not on this
# list: their truth lives elsewhere and their runtime implementations are in
# brain-mcp/domains/, which is the control plane, not the declaration plane.
DOMAIN_DIRS = ("team", "project", "goal", "infra", "context", "memory", "desk",
               "notebook", "workitem", "architecture", "project-intent")
HUMAN_CONFIRMATION_MARKERS = ("明确点头", "显式点头", "用户点头", "用户确认", "确认?")
APPROVAL_CONTEXT_MARKERS = ("approval_prepare", "approval_ref", "approval_choice", "approval_source")
KNOWN_WRITE_AUTHORITIES = {
    "domain-truth",
    "capability-catalog",
    "external-runtime",
    "adapter-external",
}


def _load_yaml(path: Path):
    with path.open(encoding="utf-8") as stream:
        return yaml.safe_load(stream) or {}


def _load_json(path: Path):
    with path.open(encoding="utf-8") as stream:
        return json.load(stream)


def _schema_registry():
    """Register context/core/*.schema.json locally by `$id`, so the manifest's `$ref`
    resolves.

    Without this registry a `$ref` is fetched as a network address, which shows up
    in CI as a timeout or a silent pass — both worse than red.
    """
    from referencing import Registry, Resource            # noqa: PLC0415

    resources = []
    schema_dirs = (SCHEMA.parent, REPO / "context" / "core")
    for path in sorted({path for root in schema_dirs for path in root.glob("*.schema.json")}):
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
    if spec.startswith("storage://"):
        address = spec[len("storage://"):]
        store_and_path = address.split("#", 1)[0]
        store_id, _, suffix = store_and_path.partition("/")
        if (not store_id or any(part in {"", ".", ".."}
                                for part in suffix.split("/") if suffix)):
            return False
        try:
            catalog = yaml.safe_load(
                (REPO / "storage" / "core" / "layout.yaml").read_text(encoding="utf-8")
            ) or {}
            known = {str(item.get("id")) for item in catalog.get("stores") or []}
        except (OSError, UnicodeError, yaml.YAMLError):
            return False
        return store_id in known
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


def _path_spec_subject(spec: str) -> str:
    """Return the path-like subject of a manifest path spec.

    Manifest paths may carry a suffix such as `$HERMES_HOME/oc.db:workitem`.
    The file path remains the authority boundary; the suffix narrows the store
    table/collection and should not break write-to-truth matching.
    """
    text = str(spec)
    head = text.split(":", 1)[0]
    if ":" in text and "/" in head:
        return head
    return text


def _write_is_covered_by_truth(write: str, truth_paths: list[str]) -> bool:
    subject = _path_spec_subject(write).rstrip("/")
    for raw in truth_paths:
        truth = _path_spec_subject(raw).rstrip("/")
        if subject == truth or write == raw:
            return True
        if "*" in truth:
            static_prefix = truth.split("*", 1)[0].rstrip("/")
            if subject == static_prefix or subject.startswith(static_prefix + "/"):
                return True
        elif truth.startswith(subject + "/"):
            return True
    return False


def _validate_write_authorities(path: Path, mutation: dict, truth_paths: list[str]) -> list[str]:
    errors = []
    writes = [str(item) for item in (mutation.get("writes") or [])]
    authority_by_write = {
        str(key): str(value)
        for key, value in (mutation.get("write_authorities") or {}).items()
    }
    for entry, authority in authority_by_write.items():
        if entry not in writes:
            errors.append("%s: mutation %s write_authorities key is not in writes: %s"
                          % (_rel(path), mutation.get("name"), entry))
        if authority not in KNOWN_WRITE_AUTHORITIES:
            errors.append("%s: mutation %s unknown write authority %s for %s"
                          % (_rel(path), mutation.get("name"), authority, entry))
        # `as_posix()`, not `str()`: str yields backslashes on Windows while
        # domain.yaml paths are always forward slashes, so this gate would fail on
        # every Windows machine. Declared paths are platform-independent repo
        # paths, so the comparison must be too.
        if authority == "capability-catalog" and entry != capability_api.CANONICAL.as_posix():
            errors.append("%s: mutation %s capability-catalog authority must target %s, got %s"
                          % (_rel(path), mutation.get("name"),
                             capability_api.CANONICAL.as_posix(), entry))

    for entry in writes:
        if _write_is_covered_by_truth(entry, truth_paths):
            continue
        if entry in authority_by_write:
            continue
        errors.append("%s: mutation %s writes outside domain truth without write_authorities: %s"
                      % (_rel(path), mutation.get("name"), entry))
    return errors


def _validate_mutation_validate_after(path: Path, mutation: dict,
                                      ops_validate: set[str]) -> list[str]:
    errors = []
    for command in mutation.get("validate_after") or []:
        if str(command) not in ops_validate:
            errors.append("%s: mutation %s validate_after must be declared in ops.validate: %s"
                          % (_rel(path), mutation.get("name"), command))
    return errors


# ── Reflective bindings ─────────────────────────────────────────────────────
#
# Migrated citizens no longer hand-write `@mcp.resource(...)` and `__name__ =`
# in their api_binding; those literals moved into `@read(address=…)` / `@write`
# on `<citizen>/manager.py`.
#
# The gate's intent is unchanged — whatever the manifest says is exposed must
# really be exposed — so instead of relaxing it, it follows the reflection one
# hop: whichever manager class `reflect.register_*(mcp, …)` points at gets
# scanned. The literals must still exist, just in another file.
#
# Still an AST scan rather than a real import: this is an offline gate run under
# a bare `python3`, and importing brain-mcp would make mcp/pydantic dependencies
# of it.

_REFLECT_REGISTRARS = ("register_tools", "register_resources")


def _constant_names(node):
    if not isinstance(node, (ast.Set, ast.List, ast.Tuple)):
        return None
    values = []
    for item in node.elts:
        if not isinstance(item, ast.Constant) or not isinstance(item.value, str):
            return None
        values.append(item.value)
    return frozenset(values)


def _reflected_registrations(path_spec: str):
    """Returns `(manager module, registrar, only)`, matching the real registration
    arguments."""
    path = REPO / path_spec
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    imported = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            for alias in node.names:
                imported[alias.asname or alias.name] = node.module
        # A first-class directory may contain a hyphen (`project-intent`).  It
        # cannot appear in a Python `from` statement, but importlib supports it.
        # Recognize the explicit, constant form without importing brain-mcp:
        #   ProjectIntentManager = importlib.import_module(
        #       "project-intent.manager").ProjectIntentManager
        if isinstance(node, ast.Assign) and len(node.targets) == 1 \
                and isinstance(node.targets[0], ast.Name) \
                and isinstance(node.value, ast.Attribute) \
                and isinstance(node.value.value, ast.Call):
            call = node.value.value
            func = call.func
            if (isinstance(func, ast.Attribute) and func.attr == "import_module"
                    and isinstance(func.value, ast.Name) and func.value.id == "importlib"
                    and call.args and isinstance(call.args[0], ast.Constant)
                    and isinstance(call.args[0].value, str)):
                imported[node.targets[0].id] = call.args[0].value
        # Brain's flat adapter namespace already owns ``infra``. The one canonical
        # architecture binding therefore obtains InfraManager through the
        # collision-safe repository loader. Teach the offline AST gate this exact
        # constant form; it remains one manager and one registration entry point.
        if (isinstance(node, ast.Assign) and len(node.targets) == 1
                and isinstance(node.targets[0], ast.Name)
                and isinstance(node.value, ast.Call)
                and isinstance(node.value.func, ast.Attribute)
                and isinstance(node.value.func.value, ast.Name)
                and node.value.func.value.id == "_repo"
                and node.value.func.attr == "infra_manager"
                and not node.value.args and not node.value.keywords):
            imported[node.targets[0].id] = "infra.manager"
    out = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if not isinstance(func, ast.Attribute) or func.attr not in _REFLECT_REGISTRARS:
            continue
        if not isinstance(func.value, ast.Name) or func.value.id != "reflect":
            continue
        if len(node.args) < 2 or not isinstance(node.args[1], ast.Name):
            continue
        module = imported.get(node.args[1].id)
        if not module:
            continue
        only = None
        for keyword in node.keywords:
            if keyword.arg == "only":
                only = _constant_names(keyword.value)
        out.append((module.replace(".", "/") + ".py", func.attr, only))
    return out


# Closed set of method kinds; the base is the only source.
_TOOL_KINDS = ("read", "compile", *_WRITE_KINDS)


def _reflected_manager_modules(path_spec: str) -> set[str]:
    return {module for module, _registrar, _only in _reflected_registrations(path_spec)}


def _manager_decorated(path_spec: str, *, registrar=None, only=None):
    """Scan one `manager.py`, returning `(tool names, resource addresses)`.

    Tool names are the methods decorated by any of the four write kinds,
    `@compile`, or an `@read` with no `address=` (the tool name *is* the method
    name; there is no mapping table). Addresses are the `@read(address="…")`
    constants.

    The kind closed set comes from `domain.operation.WRITE_KINDS` — never copy it
    here. Hardcoding it would make methods decorated by the other write kinds
    invisible to the gate, so a manifest declaring them would go red.

    `exposure="internal"` writes are skipped deliberately: by design they are not
    registered as MCP tools, and counting them as "should be exposed" would raise
    a false red.
    """
    path = REPO / path_spec
    if not path.is_file():
        return set(), set()
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    tools, addresses = set(), set()
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for decorator in node.decorator_list:
            call = decorator if isinstance(decorator, ast.Call) else None
            func = call.func if call else decorator
            kind = func.id if isinstance(func, ast.Name) else getattr(func, "attr", None)
            if kind not in _TOOL_KINDS:
                continue
            address = None
            status = "implemented"
            exposure = "tool"
            for keyword in (call.keywords if call else []):
                if keyword.arg == "address" and isinstance(keyword.value, ast.Constant):
                    address = keyword.value.value
                if keyword.arg == "status" and isinstance(keyword.value, ast.Constant):
                    status = keyword.value.value
                if keyword.arg == "exposure" and isinstance(keyword.value, ast.Constant):
                    exposure = keyword.value.value
            if status != "implemented" or exposure == "internal":
                continue
            if only is not None and node.name not in only:
                continue
            if kind == "read" and address and registrar != "register_tools":
                addresses.add(address)
            elif not (kind == "read" and address) and registrar != "register_resources":
                tools.add(node.name)
    return tools, addresses


def _reflected_surface(path_spec: str):
    """The `(tool names, resource addresses)` one binding file exposes via reflection."""
    tools, addresses = set(), set()
    for module, registrar, only in _reflected_registrations(path_spec):
        more_tools, more_addresses = _manager_decorated(
            module, registrar=registrar, only=only)
        tools |= more_tools
        addresses |= more_addresses
    return tools, addresses


def _binding_resource_templates(path_spec: str) -> set[str]:
    path = REPO / path_spec
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    templates = set()
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for decorator in node.decorator_list:
            if not isinstance(decorator, ast.Call):
                continue
            func = decorator.func
            if not isinstance(func, ast.Attribute) or func.attr != "resource":
                continue
            if decorator.args and isinstance(decorator.args[0], ast.Constant):
                value = decorator.args[0].value
                if isinstance(value, str):
                    templates.add(value)
    return templates | _reflected_surface(path_spec)[1]


def _binding_tool_names(path_spec: str) -> set[str]:
    path = REPO / path_spec
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for decorator in node.decorator_list:
                if not isinstance(decorator, ast.Call):
                    continue
                func = decorator.func
                if isinstance(func, ast.Attribute) and func.attr == "tool":
                    names.add(node.name)
                if isinstance(func, ast.Name) and func.id == "expose":
                    if decorator.args and isinstance(decorator.args[0], ast.Constant):
                        value = decorator.args[0].value
                        if isinstance(value, str):
                            names.add(value)
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if not isinstance(target, ast.Attribute) or target.attr != "__name__":
                    continue
                if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                    names.add(node.value.value)
    names |= _reflected_surface(path_spec)[0]           # follow the reflection one hop
    return names


def _mutation_execution_names(path_spec: str) -> set[str]:
    path = REPO / path_spec
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    names = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if not isinstance(func, ast.Attribute) or func.attr not in ("execute", "execute_async"):
            continue
        if not isinstance(func.value, ast.Name) or func.value.id != "MUTATION":
            continue
        if node.args and isinstance(node.args[0], ast.Constant):
            value = node.args[0].value
            if isinstance(value, str):
                names.add(value)
    return names


def _mutation_execution_sources() -> dict[str, set[str]]:
    sources: dict[str, set[str]] = {}
    roots = (REPO / "brain-mcp" / "app", REPO / "brain-mcp" / "domains")
    for root in roots:
        for path in root.rglob("*.py"):
            rel = str(path.relative_to(REPO))
            for name in _mutation_execution_names(rel):
                sources.setdefault(name, set()).add(rel)
    return sources


def _validate_mutation_entrypoint(path: Path, mutation: dict) -> list[str]:
    errors = []
    name = mutation.get("name")
    tool = mutation.get("tool")
    api_binding = mutation.get("api_binding")
    if tool != name:
        errors.append("%s: mutation %s tool must match mutation name: %s"
                      % (_rel(path), name, tool))
    if not api_binding or not _path_exists(str(api_binding)):
        errors.append("%s: mutation %s api_binding does not exist: %s"
                      % (_rel(path), name, api_binding))
        return errors
    if mutation.get("status", "implemented") != "implemented":
        return errors
    # `command_exposure: hidden` == `@write(exposure="internal")`, which by design
    # is not an MCP tool. Since it is not on the tool surface, requiring the
    # binding to expose it would make two gates rule opposite ways on one fact.
    # It still must have a traceable implementation — held by `implemented_by` and
    # `mutation_contract` below, so nothing is relaxed.
    if mutation.get("command_exposure") != "hidden":
        tool_names = _binding_tool_names(str(api_binding))
        if tool not in tool_names:
            errors.append("%s: mutation %s tool not exposed by api_binding %s: %s"
                          % (_rel(path), name, api_binding, tool))
    execution_names = _mutation_execution_names(str(api_binding))
    if name not in execution_names and not _reflect_executes_contract(str(api_binding)):
        errors.append("%s: mutation %s not executed through mutation_contract in %s"
                      % (_rel(path), name, api_binding))
    return errors


_REFLECT_MODULE = "brain-mcp/kernel/boundary/citizen_reflect.py"


def _reflect_executes_contract(path_spec: str) -> bool:
    """Write-path audit gate for reflective bindings.

    After reflection the first argument to `MUTATION.execute(name, …)` is a
    variable, so a constant scan cannot find it — but the audit did not disappear,
    it concentrated in `reflect.call_write`. So this watches that one place
    instead: a reflective binding requires `reflect.py` to really execute through
    `mutation_contract`. The day the reflector drops the audit, this goes red.
    """
    if not _reflected_manager_modules(path_spec):
        return False
    reflect_path = REPO / _REFLECT_MODULE
    if not reflect_path.is_file():
        return False
    tree = ast.parse(reflect_path.read_text(encoding="utf-8"), filename=str(reflect_path))
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if (isinstance(func, ast.Attribute)
                and func.attr in ("execute", "execute_async")
                and isinstance(func.value, ast.Name) and func.value.id == "MUTATION"):
            return True
    return False


def _implemented_read_templates(resources: dict) -> set[str]:
    return {
        str(item.get("uriTemplate"))
        for item in resources.get("read") or []
        if item.get("status") == "implemented" and item.get("uriTemplate")
    }


def _validate_resource_read_surface(path: Path, resources: dict,
                                    provider_templates: set[str],
                                    binding_templates: set[str]) -> list[str]:
    errors = []
    implemented = _implemented_read_templates(resources)
    for uri in sorted(implemented - provider_templates):
        errors.append("%s: implemented uriTemplate not provided: %s" % (_rel(path), uri))
    for uri in sorted(provider_templates - implemented):
        errors.append("%s: provider uriTemplate not declared implemented in resources.read: %s"
                      % (_rel(path), uri))
    for uri in sorted(provider_templates - binding_templates):
        errors.append("%s: provider uriTemplate not registered by api binding: %s"
                      % (_rel(path), uri))
    return errors


def _validate_disclosure_tools(path: Path, document: dict,
                               mutation_tool_domains: dict[str, str]) -> list[str]:
    errors = []
    domain = document.get("domain")
    disclosure = document.get("disclosure") or {}
    l3_tools = {
        str(item)
        for item in ((disclosure.get("l3") or {}).get("tools") or [])
    }
    mutations = document.get("mutations") or []
    mutation_by_tool = {
        str(item.get("tool")): item
        for item in mutations
        if item.get("tool")
    }
    expected = {
        str(item.get("tool"))
        for item in mutations
        if item.get("status", "implemented") == "implemented"
        and item.get("command_exposure") == "l3"
        and item.get("tool")
    }
    disclosed_mutations = l3_tools & set(mutation_by_tool)
    for tool in sorted(expected - disclosed_mutations):
        errors.append("%s: mutation command_exposure=l3 missing from disclosure.l3.tools: %s"
                      % (_rel(path), tool))
    for tool in sorted(disclosed_mutations - expected):
        errors.append("%s: mutation command_exposure=hidden listed in disclosure.l3.tools: %s"
                      % (_rel(path), tool))

    binding_paths = set(str(item) for item in (document.get("resources") or {}).get("api_bindings")
                        or [])
    binding_paths |= set(str(item.get("api_binding")) for item in mutations
                         if item.get("api_binding"))
    exposed_tools = set()
    for binding in binding_paths:
        if _path_exists(binding):
            exposed_tools |= _binding_tool_names(binding)
    for tool in sorted(l3_tools):
        owner = mutation_tool_domains.get(tool)
        if owner and owner != domain:
            errors.append("%s: disclosure.l3.tools exposes mutation from another domain %s: %s"
                          % (_rel(path), owner, tool))
            continue
        if tool not in exposed_tools:
            errors.append("%s: disclosure.l3.tools not exposed by domain api bindings: %s"
                          % (_rel(path), tool))
    return errors


def _load_team_catalogs() -> tuple[set[str], set[str], dict[str, dict], dict[str, set[str]]]:
    roster = _load_yaml(REPO / "team" / "core" / "roster.yaml")
    resources = capability_api.load(REPO)
    role_items = {
        str(item.get("name")): item
        for item in (roster.get("roles") or [])
        if isinstance(item, dict) and item.get("name")
    }
    roles = set(role_items)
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
    manager_skills_by_profile: dict[str, set[str]] = {}
    model_path = str(REPO / "team" / "materialize" / "model")
    if model_path not in sys.path:
        sys.path.insert(0, model_path)
    try:
        import roster_resolver  # noqa: PLC0415
        registry = roster_resolver.load_resources()
        for name, role in role_items.items():
            resolved = roster_resolver.resolve_resources(role, roster, registry)
            manager_skills_by_profile[name] = set(str(item) for item in
                                                  (resolved.get("skill") or []))
    except Exception:
        manager_skills_by_profile = {name: set() for name in roles}
    return roles, commands | skills, command_resources, manager_skills_by_profile


def _validate_manager(path: Path, manager: dict, roles: set[str], capability_names: set[str],
                      manager_skills_by_profile: dict[str, set[str]]) -> list[str]:
    errors = []
    if manager.get("status") != "implemented":
        return errors
    profile = manager.get("profile")
    if profile not in roles:
        errors.append("%s: implemented manager profile missing from roster: %s"
                      % (_rel(path), profile))
    for skill in manager.get("skills") or []:
        if skill not in capability_names:
            errors.append("%s: implemented manager skill missing from capability catalog: %s"
                          % (_rel(path), skill))
    if profile in roles:
        resolved_skills = manager_skills_by_profile.get(str(profile)) or set()
        for skill in manager.get("skills") or []:
            if skill in capability_names and skill not in resolved_skills:
                errors.append("%s: implemented manager skill not bound to profile %s: %s"
                              % (_rel(path), profile, skill))
    return errors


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
                  manager_skills_by_profile: dict[str, set[str]],
                  context_templates: set[str],
                  mutation_tool_domains: dict[str, str]) -> list[str]:
    errors: list[str] = []
    domain = document.get("domain") or _rel(path)

    truth = document.get("truth") or {}
    truth_paths = [str(entry) for entry in (truth.get("paths") or [])]
    if truth.get("owner") != document.get("domain"):
        errors.append("%s: truth.owner must equal domain" % _rel(path))
    for entry in truth.get("paths") or []:
        if not _path_exists(str(entry)):
            errors.append("%s: truth path does not exist: %s" % (_rel(path), entry))
    boundary = truth.get("public_read_boundary")
    if boundary and not _path_exists(str(boundary)):
        errors.append("%s: public_read_boundary does not exist: %s" % (_rel(path), boundary))

    resources = document.get("resources") or {}
    ops_validate = {
        str(item)
        for item in ((document.get("ops") or {}).get("validate") or [])
    }
    # Every Authority provider is checked only against its own manifest. Context
    # exposes a global discovery registry through context.api, but that registry
    # does not make Context the provider of every domain's Resource.
    provider_templates = set()
    binding_templates = set()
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
            continue
        binding_templates |= _binding_resource_templates(str(binding))
    errors.extend(_validate_resource_read_surface(path, resources, provider_templates,
                                                  binding_templates))
    errors.extend(_validate_disclosure_tools(path, document, mutation_tool_domains))

    for mutation in document.get("mutations") or []:
        errors.extend(_validate_write_authorities(path, mutation, truth_paths))
        errors.extend(_validate_mutation_validate_after(path, mutation, ops_validate))
        errors.extend(_validate_mutation_entrypoint(path, mutation))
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
    errors.extend(_validate_manager(path, manager, roles, capability_names,
                                    manager_skills_by_profile))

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
    roles, capability_names, command_resources, manager_skills_by_profile = _load_team_catalogs()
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

    mutation_tool_domains: dict[str, str] = {}
    mutation_name_domains: dict[str, str] = {}
    for _, document in manifests:
        domain = str(document.get("domain"))
        for mutation in document.get("mutations") or []:
            for field, registry in (("name", mutation_name_domains),
                                    ("tool", mutation_tool_domains)):
                value = mutation.get(field)
                if not value:
                    continue
                value = str(value)
                previous = registry.get(value)
                if previous is not None:
                    errors.append("mutation %s is not globally unique: %s (%s, %s)"
                                  % (field, value, previous, domain))
                else:
                    registry[value] = domain

    for path, document in manifests:
        errors.extend(_validate_one(path, document, roles, capability_names,
                                    command_resources, manager_skills_by_profile,
                                    context_templates, mutation_tool_domains))
    declared_mutations = {
        str(mutation.get("name"))
        for _, document in manifests
        for mutation in document.get("mutations") or []
        if mutation.get("name")
    }
    for name, paths in sorted(_mutation_execution_sources().items()):
        if name not in declared_mutations:
            errors.append("mutation_contract execution is not declared in domain manifests: %s (%s)"
                          % (name, ",".join(sorted(paths))))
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

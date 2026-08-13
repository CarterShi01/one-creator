#!/usr/bin/env python3
"""Compile Domain Manifests into the global Capability Catalog."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
OUT = REPO / ".gen" / "domain-capabilities.v1.json"

sys.path.insert(0, str(HERE))
import validate_domains  # noqa: E402
sys.path.insert(0, str(REPO / "team" / "materialize" / "model"))
import catalog_api as capability_api  # noqa: E402


def _load_yaml(path: Path):
    with path.open(encoding="utf-8") as stream:
        return yaml.safe_load(stream) or {}


def _source_digest(paths: list[Path]) -> str:
    digest = hashlib.sha256()
    for path in sorted(paths):
        digest.update(str(path.relative_to(REPO)).encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def _compact_domain(doc: dict) -> dict:
    truth = doc.get("truth") or {}
    resources = doc.get("resources") or {}
    manager = doc.get("manager") or {}
    return {
        "domain": doc.get("domain"),
        "title": doc.get("title"),
        "summary": doc.get("summary"),
        "truth": {
            "kind": truth.get("kind"),
            "owner": truth.get("owner"),
            "paths": list(truth.get("paths") or []),
            "public_read_boundary": truth.get("public_read_boundary"),
        },
        "refs": list((doc.get("refs") or {}).get("schemes") or []),
        "resources": {
            "providers": list(resources.get("providers") or []),
            "api_bindings": list(resources.get("api_bindings") or []),
            "read": list(resources.get("read") or []),
        },
        "mutations": list(doc.get("mutations") or []),
        "ops": dict(doc.get("ops") or {}),
        "manager": {
            "status": manager.get("status"),
            "profile": manager.get("profile"),
            "hand": manager.get("hand"),
            "skills": list(manager.get("skills") or []),
            # No `tasks`: it used to be transcribed into `.gen` and nothing downstream read it.
            "profile_ask": dict(manager.get("profile_ask") or {}),
            "note": manager.get("note"),
        },
        "commands": list(doc.get("commands") or []),
        "disclosure": dict(doc.get("disclosure") or {}),
        "context_protocol": (dict(doc.get("context_protocol") or {})
                     if doc.get("context_protocol") else None),
    }


def compile_catalog() -> dict:
    errors = validate_domains.validate()
    if errors:
        raise SystemExit("Domain manifests invalid:\n" + "\n".join("  - " + e for e in errors))

    domain_paths = [REPO / domain / "domain.yaml" for domain in validate_domains.DOMAIN_DIRS]
    domains = [_compact_domain(_load_yaml(path)) for path in domain_paths]
    _, _, command_resources, _ = validate_domains._load_team_catalogs()
    command_paths = []
    for domain in domains:
        for item in domain["commands"]:
            if item.get("status") == "implemented":
                command_paths.append(REPO / "team" / "core" / "commands" /
                                     ("%s.md" % item["name"]))
    catalog_path = capability_api.catalog_path(REPO, require=True)
    source_paths = domain_paths + [catalog_path] + command_paths

    refs = {}
    resources = {}
    mutations = {}
    commands = {}
    managers = {}
    contexts = {}
    for domain in domains:
        name = domain["domain"]
        for scheme in domain["refs"]:
            refs[scheme] = name
        for item in domain["resources"]["read"]:
            resources[item["uriTemplate"]] = {
                "domain": name,
                "visibility": item["visibility"],
                "status": item["status"],
            }
        for item in domain["mutations"]:
            mutations[item["name"]] = {
                "domain": name,
                "kind": item["kind"],
                "approval": item["approval"],
                "tool": item.get("tool"),
                "api_binding": item.get("api_binding"),
                # `exposure` must pass through. Without it downstream
                # `disclosure_catalog.mutation_tools()` cannot filter internal
                # writes, so the tool surface names methods never registered as
                # tools.
                "exposure": item.get("exposure"),
                "command_exposure": item.get("command_exposure"),
                "status": item.get("status", "implemented"),
            }
        for item in domain["commands"]:
            command_name = item["name"]
            resource = command_resources.get(command_name) or {}
            frontmatter = validate_domains._command_frontmatter(command_name)
            commands[item["name"]] = {
                "domain": name,
                "purpose": item["purpose"],
                "phases": list(item.get("phases") or []),
                "status": item["status"],
                "description": frontmatter.get("description")
                or resource.get("description"),
                "argument_hint": ((resource.get("command") or {}).get("argument-hint")
                                  or frontmatter.get("argument-hint")),
                "command_file": "team/core/commands/%s.md" % command_name,
            }
        manager = domain["manager"]
        profile = manager.get("profile")
        if profile:
            managers[profile] = {
                "domain": name,
                "status": manager["status"],
                "hand": manager.get("hand"),
                "skills": manager.get("skills") or [],
                "profile_ask": manager.get("profile_ask") or {},
            }
        context_protocol = domain.get("context_protocol")
        if context_protocol:
            contexts[name] = dict(context_protocol)

    return {
        "schema_version": 1,
        "generated_by": "domain/ops/gen-domain-capabilities.py",
        "sources": [str(path.relative_to(REPO)) for path in source_paths],
        "source_sha256": _source_digest(source_paths),
        "domains": domains,
        "indexes": {
            "refs_by_scheme": dict(sorted(refs.items())),
            "resources_by_uriTemplate": dict(sorted(resources.items())),
            "mutations_by_name": dict(sorted(mutations.items())),
            "commands_by_name": dict(sorted(commands.items())),
            "managers_by_profile": dict(sorted(managers.items())),
            "contexts_by_domain": dict(sorted(contexts.items())),
        },
    }


def _render(catalog: dict) -> str:
    return json.dumps(catalog, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true",
                        help="fail if the committed catalog is not up to date")
    parser.add_argument("--out", default=str(OUT))
    args = parser.parse_args()

    rendered = _render(compile_catalog())
    out = Path(args.out)
    if args.check:
        try:
            current = out.read_text(encoding="utf-8")
        except OSError:
            print("✗ Capability Catalog missing: %s" % out.relative_to(REPO))
            return 1
        if current != rendered:
            print("✗ Capability Catalog is stale: %s" % out.relative_to(REPO))
            return 1
        print("✓ Capability Catalog is up to date: %s" % out.relative_to(REPO))
        return 0

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(rendered, encoding="utf-8")
    print("✓ wrote %s" % out.relative_to(REPO))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

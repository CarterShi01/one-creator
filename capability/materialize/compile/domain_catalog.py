#!/usr/bin/env python3
"""Compile Domain Manifest files into a derived capability/disclosure catalog."""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
OUT = os.path.join(REPO, "capability", ".gen", "domain-catalog.json")
KNOWN_UNMANIFESTED_RESOURCE_TEMPLATES = [
    "board://{project}/mine",
    "notebook://{path}",
]


def _load_yaml(path):
    with open(path, encoding="utf-8") as stream:
        return yaml.safe_load(stream) or {}


def _manifest_paths():
    return sorted(glob.glob(os.path.join(REPO, "*", "domain.yaml")))


def _resource_key(entry):
    return entry.get("uriTemplate") or entry.get("uri") or ""


def _domain_record(manifest):
    resources = manifest.get("resources") or {}
    disclosure = manifest.get("disclosure") or {}
    return {
        "domain": manifest["domain"],
        "title": manifest.get("title") or manifest["domain"],
        "summary": manifest.get("summary") or "",
        "truth": {
            "kind": (manifest.get("truth") or {}).get("kind"),
            "owner": (manifest.get("truth") or {}).get("owner"),
            "paths": (manifest.get("truth") or {}).get("paths") or [],
            "runtime_paths": (manifest.get("truth") or {}).get("runtime_paths") or [],
            "public_read_boundary": (manifest.get("truth") or {}).get("public_read_boundary"),
        },
        "refs": (manifest.get("refs") or {}).get("schemes") or [],
        "resource_templates": sorted(
            entry["uriTemplate"] for entry in resources.get("read") or []
            if entry.get("uriTemplate")),
        "resource_uris": sorted(
            entry["uri"] for entry in resources.get("read") or []
            if entry.get("uri")),
        "mutations": sorted((
            {
                "name": mutation.get("name"),
                "kind": mutation.get("kind"),
                "approval": mutation.get("approval"),
                "writes": mutation.get("writes") or [],
                "implemented_by": mutation.get("implemented_by"),
                "validate_after": mutation.get("validate_after") or [],
            }
            for mutation in manifest.get("mutations") or []
        ), key=lambda item: item["name"] or ""),
        "manager": {
            "profile": (manifest.get("manager") or {}).get("profile"),
            "status": (manifest.get("manager") or {}).get("status", "implemented"),
            "skills": (manifest.get("manager") or {}).get("skills") or [],
            "tasks": (manifest.get("manager") or {}).get("tasks") or [],
        },
        "commands": sorted(command.get("name") for command in manifest.get("commands") or []
                           if command.get("name")),
        "disclosure": {
            "l0": (disclosure.get("l0") or {}).get("route"),
            "l1": (disclosure.get("l1") or {}).get("command_bundle"),
            "l2": sorted((disclosure.get("l2") or {}).get("resources") or []),
            "l3": sorted((disclosure.get("l3") or {}).get("tools") or []),
        },
    }


def build_catalog():
    domains = []
    for path in _manifest_paths():
        domains.append(_domain_record(_load_yaml(path)))
    domains.sort(key=lambda item: item["domain"])

    resource_templates = []
    resource_uris = []
    mutations = []
    managers = []
    commands = []
    for domain in domains:
        name = domain["domain"]
        resource_templates.extend({"domain": name, "uriTemplate": value}
                                  for value in domain["resource_templates"])
        resource_uris.extend({"domain": name, "uri": value}
                             for value in domain["resource_uris"])
        mutations.extend({"domain": name, **mutation}
                         for mutation in domain["mutations"])
        if domain["manager"].get("profile"):
            managers.append({"domain": name, **domain["manager"]})
        commands.extend({"domain": name, "name": value}
                        for value in domain["commands"])

    return {
        "schema_version": 1,
        "source": "domain.yaml",
        "note": "Generated from Domain Manifest files. Do not edit by hand.",
        "domains": domains,
        "capability_catalog": {
            "resource_templates": sorted(resource_templates,
                                         key=lambda item: (item["domain"], item["uriTemplate"])),
            "resource_uris": sorted(resource_uris,
                                    key=lambda item: (item["domain"], item["uri"])),
            "mutations": sorted(mutations,
                                key=lambda item: (item["domain"], item["name"] or "")),
            "manager_profiles": sorted(managers,
                                       key=lambda item: (item["domain"], item["profile"] or "")),
            "command_bundles": sorted(commands,
                                      key=lambda item: (item["domain"], item["name"])),
        },
        "residuals": {
            "unmanifested_resource_templates": KNOWN_UNMANIFESTED_RESOURCE_TEMPLATES,
        },
    }


def render(catalog):
    return json.dumps(catalog, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true",
                        help="fail if the committed catalog is stale")
    parser.add_argument("--output", default=OUT)
    args = parser.parse_args(argv)

    payload = render(build_catalog())
    if args.check:
        try:
            current = open(args.output, encoding="utf-8").read()
        except OSError:
            current = None
        if current != payload:
            print(f"domain catalog stale: {os.path.relpath(args.output, REPO)}", file=sys.stderr)
            return 1
        print("domain catalog check: ok")
        return 0

    os.makedirs(os.path.dirname(args.output), exist_ok=True)
    with open(args.output, "w", encoding="utf-8") as stream:
        stream.write(payload)
    print(os.path.relpath(args.output, REPO))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

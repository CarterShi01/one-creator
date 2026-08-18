#!/usr/bin/env python3
"""Validate source parity, release integrity and module boundaries."""
from __future__ import annotations

import ast
import hashlib
import json
import sys
from pathlib import Path

PROFILE = Path(__file__).resolve().parents[1]
REPO = PROFILE.parent
for path in (PROFILE, REPO):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import team.api as team_api  # noqa: E402
from profile_release import build, drift  # noqa: E402

RELEASE = PROFILE / ".gen" / "release"


def chk(label, condition, detail=None):
    print(("  ✓ " if condition else "  ✗ ") + label
          + ("" if condition else f" | {detail!r}"))
    if not condition:
        raise AssertionError(label)


def _imports(root: Path, banned: set[str]):
    leaks = []
    for path in root.rglob("*.py"):
        if ".gen" in path.parts:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            module = None
            if isinstance(node, ast.ImportFrom):
                module = node.module
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.split(".")[0] in banned:
                        leaks.append(f"{path.relative_to(REPO)}:{node.lineno}:{alias.name}")
            if module and module.split(".")[0].replace("_", "-") in banned:
                leaks.append(f"{path.relative_to(REPO)}:{node.lineno}:{module}")
    return leaks


def main() -> int:
    expected = build(REPO)
    changed = drift(expected, RELEASE)
    chk("release has no drift", not changed, changed[:10])
    catalog = json.loads((RELEASE / "catalog.json").read_text(encoding="utf-8"))
    profiles = catalog["profiles"]
    release_resources = {item["ref"]: item for item in catalog["resources"]}
    system = [item for item in profiles if item["kind"] == "system"]
    business = [item for item in profiles if item["kind"] == "business"]
    # 44 → 45,7 → 8:activity 域带自己的 operator(`activity-manager`),
    # 与其余七个域一样直接编译成 System Profile。改这两个数**必须同时**改 ——
    # 只改总数会让「多出来的那一个是 system 还是 business」失去判据。
    chk("45 legacy identities are represented", len(profiles) == 45, len(profiles))
    chk("8 Domain operators compile directly to System Profile", len(system) == 8, len(system))
    chk("remaining roles compile to Business Profile", len(business) == 37, len(business))
    required_team_resources = {item["ref"] for profile in profiles
                               for group in ("resources", "plugins")
                               for item in profile["requirements"][group]
                               if item["ref"].startswith("team://resource/")}
    chk("all Team requirements have release descriptors",
        required_team_resources == set(release_resources),
        sorted(required_team_resources ^ set(release_resources)))
    chk("MCP descriptors contain no binding/endpoint",
        all("acquisition" not in item for item in release_resources.values()
            if item["kind"] == "mcp"))

    by_name = {item["ref"].rsplit("/", 1)[-1]: item for item in profiles}
    for role in team_api.role_views():
        name = role["name"]
        profile = by_name.get(name)
        chk(f"{name}: profile exists", profile is not None)
        chk(f"{name}: routing description parity",
            profile["identity"]["routing_description"] == role["description"])
        chk(f"{name}: discovery description is bounded",
            0 < len(profile["identity"]["discovery_description"]) <= 180)
        chk(f"{name}: primary Hand parity",
            profile["applicability"]["primary_hand"] == f"hand://{role['hand']}")
        requirements = profile["requirements"]
        chk(f"{name}: skill parity",
            {item.get("source_name") for item in requirements["skills"]}
            == set(role.get("skills") or ()))
        profile_mcp = {item.get("source_name") for item in requirements["resources"]
                       if item.get("source_name")}
        chk(f"{name}: MCP parity", profile_mcp == set(role.get("mcp") or ()))
        expected_connector_ops = {
            team_api.connector_operation_ref(connector, wire_name)
            for connector, allow in (role.get("mcp_grants") or {}).items()
            for wire_name in allow or ()
        }
        chk(f"{name}: connector operation parity",
            {item["ref"] for item in requirements["operations"]
             if item["ref"].startswith("connector://")} == expected_connector_ops)
        chk(f"{name}: plugin parity",
            {item.get("source_name") for item in requirements["plugins"]}
            == set(role.get("plugins") or ()))

    content_records = {item["ref"]: item for item in catalog["contents"]}
    referenced = {ref for profile in profiles
                  for ref in profile["identity"]["instructions"]}
    referenced |= {item["content_ref"] for profile in profiles
                   for item in profile["requirements"]["skills"]
                   if item.get("content_ref")}
    chk("all referenced content records exist", referenced <= set(content_records),
        sorted(referenced - set(content_records)))
    for record in content_records.values():
        path = RELEASE / "content" / "sha256" / record["digest"].split(":", 1)[1]
        chk(f"content blob exists: {record['ref']}", path.is_file())
        body = path.read_bytes()
        chk(f"content digest: {record['ref']}",
            "sha256:" + hashlib.sha256(body).hexdigest() == record["digest"])
        chk(f"content size: {record['ref']}", len(body) == record["size"])

    forbidden = {"wire_name", "endpoint", "endpoint_template", "native_path", "token"}
    def keys(value):
        if isinstance(value, dict):
            return set(value) | set().union(*(keys(item) for item in value.values()), set())
        if isinstance(value, list):
            return set().union(*(keys(item) for item in value), set())
        return set()
    leaked = keys(catalog) & forbidden
    chk("Profile identity/release has no wire/deployment/secret fields", not leaked, leaked)
    chk("Agent Profile does not import Brain or Distribution",
        not _imports(PROFILE, {"brain-mcp", "brain_mcp", "distribution"}))
    chk("Team does not import Agent Profile",
        not _imports(REPO / "team", {"agent-profile", "agent_profile"}))
    print("AgentProfile validation: all green")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

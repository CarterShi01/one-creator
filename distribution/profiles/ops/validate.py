#!/usr/bin/env python3
"""Validate Distribution-owned Role/Skill materialization and release integrity."""
from __future__ import annotations

import ast
import hashlib
import json
import sys
from pathlib import Path

PROFILE = Path(__file__).resolve().parents[1]
DIST = PROFILE.parent
REPO = DIST.parent
RELEASE = DIST / ".gen" / "profiles"
# Repository first: Profile has its own ``business/team`` package, which must
# not shadow the declaration authority at repository ``team/api.py``.
for path in (REPO, PROFILE):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from oc_app.domains.team import public_api as team_api  # noqa: E402
from profile_release import build, drift  # noqa: E402


def chk(label: str, condition: bool, detail=None) -> None:
    print(("  ✓ " if condition else "  ✗ ") + label + ("" if condition else f" | {detail!r}"))
    if not condition: raise AssertionError(label)


def imports(root: Path, banned: set[str]) -> list[str]:
    leaks: list[str] = []
    for path in root.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            names = [alias.name for alias in node.names] if isinstance(node, ast.Import) else [node.module] if isinstance(node, ast.ImportFrom) and node.module else []
            for name in names:
                if name.split(".")[0].replace("_", "-") in banned:
                    leaks.append(f"{path.relative_to(REPO)}:{node.lineno}:{name}")
    return leaks


def key_set(value):
    if isinstance(value, dict): return set(value).union(*(key_set(item) for item in value.values()))
    if isinstance(value, list): return set().union(*(key_set(item) for item in value))
    return set()


def main() -> int:
    expected = build(REPO)
    changed = drift(expected, RELEASE)
    chk("release has no drift", not changed, changed[:10])
    catalog = json.loads((RELEASE / "catalog.json").read_text(encoding="utf-8"))
    profiles = catalog["profiles"]
    system = [item for item in profiles if item["kind"] == "system"]
    business = [item for item in profiles if item["kind"] == "business"]
    chk("all Role identities are materialized", len(profiles) == 45, len(profiles))
    chk("Domain operators are native system profiles", len(system) == 8, len(system))
    chk("Team roles are business profiles", len(business) == 37, len(business))
    contents = {item["ref"]: item for item in catalog["contents"]}
    refs = {ref for profile in profiles for ref in profile["identity"]["instructions"]}
    refs |= {item["content_ref"] for profile in profiles for item in profile["requirements"]["skills"] if item.get("content_ref")}
    chk("all profile content is released", refs <= set(contents), sorted(refs - set(contents)))
    for record in contents.values():
        blob = RELEASE / "content" / "sha256" / record["digest"].split(":", 1)[1]
        chk(f"content blob: {record['ref']}", blob.is_file() and len(blob.read_bytes()) == record["size"])
        chk(f"content digest: {record['ref']}", "sha256:" + hashlib.sha256(blob.read_bytes()).hexdigest() == record["digest"])
    by_name = {item["ref"].rsplit("/", 1)[-1]: item for item in profiles}
    for role in team_api.role_views():
        profile = by_name.get(role["name"])
        chk(f"{role['name']}: role projection", profile is not None and profile["identity"]["routing_description"] == role["description"])
        expected_grants = set(role.get("oc_app_grants") or ())
        actual_grants = {item["ref"].removeprefix("oc-app://tool/") for item in profile["requirements"]["operations"] if item["ref"].startswith("oc-app://tool/")}
        chk(f"{role['name']}: OC App grants", actual_grants == expected_grants, sorted(actual_grants ^ expected_grants))
    chk("release excludes deployment and secret fields", not (key_set(catalog) & {"wire_name", "endpoint", "endpoint_template", "native_path", "token"}))
    retiring = {"brain" + "-mcp", "brain" + "_mcp", "agent" + "-profile", "agent" + "_profile"}
    chk("Distribution profile compiler has no retiring-root dependency", not imports(PROFILE, retiring))
    print("Distribution profile validation: all green")
    return 0


if __name__ == "__main__": raise SystemExit(main())

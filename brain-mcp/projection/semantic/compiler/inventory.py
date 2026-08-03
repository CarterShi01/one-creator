#!/usr/bin/env python3
"""Enumerate public surfaces without attempting to infer their meaning."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import runpy
import sys
from pathlib import Path
from typing import Dict, List

import yaml

from catalog import CARDS_ROOT, GEN_ROOT, REPO_ROOT, cockpit_root, load_cards

FM_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.DOTALL)


def _quoted_values(block: str) -> List[str]:
    return sorted(set(re.findall(r'["\']([a-z][a-z0-9._/-]*)["\']', block)))


def nav_keys(cockpit_root: Path) -> List[str]:
    text = (cockpit_root / "contract" / "surface.ts").read_text(encoding="utf-8")
    match = re.search(r"NAV_KEYS\s*=\s*\[(.*?)\]\s*as const", text, re.DOTALL)
    return _quoted_values(match.group(1)) if match else []


def panel_routes(cockpit_root: Path) -> List[Dict[str, str]]:
    text = (cockpit_root / "panel" / "src" / "server.ts").read_text(encoding="utf-8")
    routes = [
        {"method": method, "path": path}
        for method, path in re.findall(
            r'req\.method\s*===\s*"(GET|POST|PUT|PATCH|DELETE)"\s*&&\s*path\s*===\s*"([^"]+)"',
            text,
        )
    ]
    return sorted(routes, key=lambda item: (item["path"], item["method"]))


def brain_tools() -> List[str]:
    persona = runpy.run_path(str(REPO_ROOT / "brain-mcp" / "gate" / "persona.py"))
    return sorted(set(persona["COCKPIT_SURFACE"]) | set(persona["PANEL_SURFACE"]))


def commands() -> List[str]:
    root = REPO_ROOT / "team" / "core" / "commands"
    return sorted(path.stem for path in root.glob("*.md") if path.name.lower() != "readme.md")


def current_design() -> List[str]:
    result = []
    for path in sorted((REPO_ROOT / "docs" / "design").glob("*.md")):
        if path.name.lower() == "readme.md":
            continue
        match = FM_RE.match(path.read_text(encoding="utf-8"))
        if not match:
            continue
        frontmatter = yaml.safe_load(match.group(1)) or {}
        if frontmatter.get("status") == "current":
            result.append(path.name)
    return result


def build_inventory(cockpit_root: Path) -> Dict[str, object]:
    cards, errors = load_cards(CARDS_ROOT)
    if errors:
        raise RuntimeError("\n".join(errors))
    nav = nav_keys(cockpit_root)
    routes = panel_routes(cockpit_root)
    tools = brain_tools()
    command_names = commands()
    designs = current_design()
    discovered = {
        "cockpit_nav_keys": nav,
        "panel_routes": routes,
        "brain_tools": tools,
        "commands": command_names,
        "current_design": designs,
    }
    source_inputs = json.dumps({
        "brain_tools": tools,
        "commands": command_names,
        "current_design": designs,
        "semantic_card_ids": [card["id"] for card in cards],
    }, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    cockpit_inputs = json.dumps({"nav": nav, "routes": routes}, sort_keys=True, separators=(",", ":"))
    return {
        "schema_version": 1,
        "source_revision": "sha256:" + hashlib.sha256(source_inputs.encode("utf-8")).hexdigest(),
        "cockpit_revision": "sha256:" + hashlib.sha256(cockpit_inputs.encode("utf-8")).hexdigest(),
        "discovered": discovered,
        "counts": {
            "cockpit_nav_keys": len(nav),
            "panel_routes": len(routes),
            "brain_tools": len(tools),
            "commands": len(command_names),
            "current_design": len(designs),
            "semantic_cards": len(cards),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--cockpit-root",
        type=Path,
        # 合仓后 cockpit 就在本仓内。复用 `catalog.cockpit_root()`,它同时认合仓布局
        # (`<repo>/cockpit`,优先)与分仓遗留(`../oc-cockpit`),并可用 OC_COCKPIT_ROOT 覆盖 ——
        # 定位逻辑只写一处,免得两个编译器对"cockpit 在哪"给出不同答案。
        default=None,
        help="path to the cockpit tree (default: auto-detect, see catalog.cockpit_root)",
    )
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    root = args.cockpit_root or cockpit_root()
    if root is None:
        print(
            "ERROR cockpit tree not found — inventory 枚举的是 cockpit 的公开表面,没有它就无从枚举。"
            "(set OC_COCKPIT_ROOT, or run where <repo>/cockpit exists)",
            file=sys.stderr,
        )
        return 1
    document = build_inventory(Path(root).resolve())
    expected = json.dumps(document, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    target = GEN_ROOT / "inventory.json"
    if args.check:
        if not target.is_file() or target.read_text(encoding="utf-8").replace("\r\n", "\n") != expected:
            print(f"DRIFT {target}")
            return 1
        print("PASS semantic inventory checked")
        return 0
    GEN_ROOT.mkdir(parents=True, exist_ok=True)
    target.write_text(expected, encoding="utf-8")
    print(f"PASS semantic inventory built: {document['counts']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

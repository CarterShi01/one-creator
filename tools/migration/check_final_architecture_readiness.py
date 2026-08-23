#!/usr/bin/env python3
"""Report whether the final OC architecture retirement gates are satisfied."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


REPO = Path(__file__).resolve().parents[2]
RETIRING_ROOTS = ("brain" + "-mcp", "agent" + "-profile", "domain")
LEGACY_TERMS = ("brain" + "-mcp", "brain" + "_mcp", "OC_" + "BRAIN",
                "oc_app" + "_bridge", "WIRING" + ".wire", "citizen" + "_reflect")
SCAN_ROOTS = ("oc_app", "runner", "cockpit", "distribution", "storage", "infra", "external", "tools")
TEXT_SUFFIXES = {".py", ".ts", ".tsx", ".js", ".mjs", ".sh", ".yml", ".yaml", ".json", ".md"}
NON_PRODUCTION_PARTS = {
    "node_modules", "dist", ".gen", ".state", "reference", "archive", "assets",
    "tests", "test", "e2e", "docs", "declaration_data", "fixtures",
}


def _matches(term: str) -> list[str]:
    found = []
    for name in SCAN_ROOTS:
        root = REPO / name
        if not root.exists():
            continue
        for path in root.rglob("*"):
            if (not path.is_file() or path.suffix not in TEXT_SUFFIXES
                    or NON_PRODUCTION_PARTS.intersection(path.parts)
                    or path.name.startswith(("README", "PLAN", "DEPLOY", "fixture."))):
                continue
            if term in path.read_text(encoding="utf-8", errors="replace"):
                found.append(str(path.relative_to(REPO)))
    return sorted(found)


def report() -> dict:
    roots = {name: (REPO / name).exists() for name in RETIRING_ROOTS}
    references = {term: _matches(term) for term in LEGACY_TERMS}
    return {
        "schema": "oc.final-architecture-readiness/2",
        "retiring_roots": roots,
        "production_legacy_references": references,
    }


def complete(value: dict[str, Any]) -> bool:
    return (
        not any(value["retiring_roots"].values())
        and not any(value["production_legacy_references"].values())
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--strict", action="store_true", help="fail unless every final deletion gate is true")
    parser.add_argument("--out", type=Path, help="write the JSON receipt here")
    args = parser.parse_args()
    value = report()
    value["complete"] = complete(value)
    text = json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    print(text, end="")
    return 0 if value["complete"] or not args.strict else 1


if __name__ == "__main__":
    raise SystemExit(main())

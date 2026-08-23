#!/usr/bin/env python3
"""Report whether the final OC architecture retirement gates are satisfied.

The migration deliberately has a long period where the native application and
the legacy Brain run side-by-side.  A green unit test must not be mistaken for
a completed cutover, so this check reads the migration ledgers and the checked
in deployment topology.  It is informational by default; ``--strict`` is the
final deletion gate and returns non-zero until every retirement condition is
true.
"""
from __future__ import annotations

import argparse
import json
import subprocess
from collections import Counter
from pathlib import Path
from typing import Any

import yaml


REPO = Path(__file__).resolve().parents[2]
WORK = REPO / "docs" / "work" / "contexture-oc-app-migration"
RETIRING_ROOTS = ("brain-mcp", "agent-profile", "domain")
LEGACY_TERMS = ("brain-mcp", "agent-profile", "OC_BRAIN", "oc_app_bridge", "WIRING.wire", "citizen_reflect")


def _yaml(name: str) -> dict[str, Any]:
    return yaml.safe_load((WORK / name).read_text(encoding="utf-8")) or {}


def _matches(term: str) -> int:
    result = subprocess.run(
        ["rg", "-l", term, "--glob", "!docs/adr/archive/**", "--glob", "!docs/handoff/**",
         "--glob", "!oc_app/domains/team/assets/**"],
        cwd=REPO, text=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=False,
    )
    return len([line for line in result.stdout.splitlines() if line])


def report() -> dict[str, Any]:
    application = _yaml("all-application.yaml").get("items") or []
    consumers = _yaml("consumers.yaml").get("consumers") or []
    persistence = _yaml("persistence.yaml").get("stores") or []
    roots = {name: sum(1 for path in (REPO / name).rglob("*") if path.is_file())
             for name in RETIRING_ROOTS}
    return {
        "schema": "oc.final-architecture-readiness/1",
        "application": {
            "total": len(application),
            "status": dict(sorted(Counter(str(row.get("status") or "unknown") for row in application).items())),
            "unowned": [str(row.get("legacy_id")) for row in application if not row.get("target")],
        },
        "consumers": {
            "total": len(consumers),
            "status": dict(sorted(Counter(str(row.get("status") or "unknown") for row in consumers).items())),
            "pending": [str(row.get("id")) for row in consumers
                        if row.get("status") not in {"migrated", "explicitly_retired"}],
        },
        "persistence": {"total": len(persistence), "unassigned": [str(row.get("id")) for row in persistence
                                                                     if not row.get("owner")]},
        "retiring_roots": roots,
        "legacy_reference_file_counts": {term: _matches(term) for term in LEGACY_TERMS},
    }


def complete(value: dict[str, Any]) -> bool:
    return (
        not value["application"]["unowned"]
        and not value["consumers"]["pending"]
        and not value["persistence"]["unassigned"]
        and not any(value["retiring_roots"].values())
        and not any(value["legacy_reference_file_counts"].values())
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

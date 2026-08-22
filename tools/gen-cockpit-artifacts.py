#!/usr/bin/env python3
"""Generate the cockpit-side closed sets from brain's source of truth.

Both classes of drift this cures had one cause: the same truth hand-copied a second
time. Putting the two copies in one commit is not the same as requiring them to
agree — something must pin them at build time, and the `.gen.ts` this produces is
that pin.

What is generated: the *members* of the closed sets — which tools exist and which
are writes. That follows brain.

What is not generated: the full `ToolDescriptor`. Three reasons — the
`maxLength`/`enum` inside `inputSchema` are the panel's own defence-in-depth,
stricter than brain's, and generating would flatten them; the `ui.*` tools do not
exist in brain at all, and brain should not know what the pages are called; and
authorization, surfaces and semantics are presentation and authorization
judgements that belong to the cockpit.

Usage:

    python3 tools/gen-cockpit-artifacts.py            # write
    python3 tools/gen-cockpit-artifacts.py --check    # exit 1 on drift (for CI)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "brain-mcp"))

import _paths  # noqa: F401,E402
import disclosure_catalog as DISCLOSURE  # noqa: E402
import persona as P  # noqa: E402

CONTRACT = REPO / "cockpit" / "contract"
BANNER = "// Generated — do not hand-edit. Produced by `tools/gen-cockpit-artifacts.py` from brain's own source of truth.\n// Editing this file does not change brain's behavior, it only makes the next `--check` report drift.\n"


def _ts_list(name: str, items) -> str:
    body = "".join(f'  "{item}",\n' for item in sorted(items))
    return f"export const {name} = [\n{body}] as const;\n"


def brain_surface_ts() -> str:
    digest = hashlib.sha256(
        json.dumps(sorted(P.PANEL_SURFACE), ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    return (
        BANNER
        + "//\n"
        + "// BRAIN_PANEL_SURFACE is the maximum set of brain tools a compromised\n"
        + "// public panel process could call — panel's own blast radius.\n"
        + "//\n"
        + "// This used to be narrower than what a model could reach in any given turn,\n"
        + "// since a separate per-turn tool manifest sat in front of it. That layer is\n"
        + "// gone along with the panel-side function-calling orchestrator, so this set\n"
        + "// is now the only layer left — it must actually be narrowed to what the\n"
        + "// panel needs.\n\n"
        + _ts_list("BRAIN_PANEL_SURFACE", P.PANEL_SURFACE)
        + "\n"
        + f'export const BRAIN_SURFACE_REVISION = "sha256:{digest}";\n'
    )


def board_actions_ts() -> str:
    actions = sorted(set("board." + t[len("kanban_"):] for t in P.BOARD_WRITES)
                     | set(getattr(P, "BOARD_WRITE_ALIASES", {})))
    return (
        BANNER
        + "//\n"
        + "// The closed set of board write actions allowed on the public side,\n"
        + "// mapped from persona.py's own board-writes set (isomorphic to the\n"
        + "// naming used on the panel side).\n"
        + "//\n"
        + "// Three actions deliberately excluded, each a judged safety decision,\n"
        + "// not a gap: claim is an executing hand's own action, and a person\n"
        + "// claiming would race the dispatcher for the same run; sweep is a\n"
        + "// housekeeping primitive, not a work surface; and editing dependency\n"
        + "// edges means editing the execution plan itself, an entirely different\n"
        + "// risk tier.\n\n"
        + _ts_list("BOARD_ACTIONS", actions)
    )


def mutation_approvals_ts() -> str:
    catalog = DISCLOSURE.load()
    # `indexes.mutations_by_name` is deliberately only a lookup index (name →
    # domain).  The full approval policy remains on the normalized mutation
    # record returned by the catalog API.  Reading the index here silently
    # generated an empty set, leaving the public Panel unable to prepare any
    # of the bindings now required by the write boundary.
    tools = sorted(
        item.get("tool") or name
        for name, item in DISCLOSURE.mutations(catalog).items()
        if item.get("approval") == "explicit-human-confirmation"
    )
    digest = hashlib.sha256(
        json.dumps(tools, ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    return (
        BANNER
        + "//\n"
        + "// The closed set of mutation tools requiring a durable one-use approval binding,\n"
        + "// derived from Brain SurfaceRegistry's own approval field.\n"
        + "// The panel obtains the binding with approval_binding_prepare and passes\n"
        + "// to these tools; whether a call is actually allowed is still decided by\n"
        + "// brain MCP's own persona/surface and mutation_contract.\n\n"
        + _ts_list("EXPLICIT_CONFIRMATION_TOOLS", tools)
        + "\n"
        + "export type ExplicitConfirmationTool = (typeof EXPLICIT_CONFIRMATION_TOOLS)[number];\n"
        + f'export const MUTATION_APPROVALS_REVISION = "sha256:{digest}";\n'
    )


OUTPUTS = {
    CONTRACT / "brain-surface.gen.ts": brain_surface_ts,
    CONTRACT / "board-actions.gen.ts": board_actions_ts,
    CONTRACT / "mutation-approvals.gen.ts": mutation_approvals_ts,
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="exit 1 on drift, never writes to disk")
    args = parser.parse_args()

    drift = []
    for path, build in OUTPUTS.items():
        want = build()
        have = path.read_text(encoding="utf-8").replace("\r\n", "\n") if path.is_file() else None
        if have != want:
            drift.append(path)
            if not args.check:
                path.parent.mkdir(parents=True, exist_ok=True)
                # the cockpit tree enforces LF: an overwrite release requires identical bytes for identical content
                with path.open("w", encoding="utf-8", newline="") as stream:
                    stream.write(want)

    if args.check and drift:
        for path in drift:
            print(f"DRIFT {path}", file=sys.stderr)
        print(
            "\nGenerated output does not match brain-mcp/kernel/boundary/persona.py — run "
            "`python3 tools/gen-cockpit-artifacts.py` to regenerate and commit.",
            file=sys.stderr,
        )
        return 1
    print(f"PASS cockpit artifacts {'checked' if args.check else 'built'} ({len(OUTPUTS)} files)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

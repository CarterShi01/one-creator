#!/usr/bin/env python3
"""Contract checks for roster-transparent Omnigent Agent materialization."""
from __future__ import annotations

import tempfile
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[4]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from hands.providers.omnigent.materialize_agents import (
    MaterializationError, compile_bundles, stale_outputs, write_bundles,
)


CONFIG = """\
spec_version: 1
name: {name}
executor:
  type: omnigent
  config:
    harness: pi
tools: {{}}
"""


def declare(provider: Path, bundle_id: str) -> Path:
    root = provider / "operations" / "agents" / bundle_id
    root.mkdir(parents=True)
    (root / "config.yaml").write_text(
        CONFIG.format(name=f"operator_{bundle_id}"), encoding="utf-8",
    )
    return root


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="oc-agent-materialization-") as directory:
        repo = Path(directory)
        provider = repo / "hands" / "providers" / "omnigent"
        canonical = provider / "instructions" / "OC-HAND-BASE.md"
        canonical.parent.mkdir(parents=True)
        canonical.write_text("# Shared\n\nUse the configured MCP.\n", encoding="utf-8")
        output = repo / ".gen" / "omnigent" / "agents"

        # The mechanism has no minimum roster and does not name any Agent.
        write_bundles(provider_root=provider, output_root=output)
        assert not stale_outputs(provider_root=provider, output_root=output)

        first = declare(provider, "first")
        write_bundles(provider_root=provider, output_root=output)
        first_body = (output / "first" / "INSTRUCTIONS.md").read_text(encoding="utf-8")
        assert "Use the configured MCP." in first_body
        assert not stale_outputs(provider_root=provider, output_root=output)
        assert not (first / "INSTRUCTIONS.md").exists()

        # Discovery is directory-driven: a new declaration needs no roster edit.
        declare(provider, "second")
        assert stale_outputs(provider_root=provider, output_root=output)
        write_bundles(provider_root=provider, output_root=output)
        assert (output / "second" / "config.yaml").is_file()
        assert "instructions: INSTRUCTIONS.md" in (
            output / "second" / "config.yaml"
        ).read_text(encoding="utf-8")
        assert (output / "second" / "INSTRUCTIONS.md").read_text(
            encoding="utf-8",
        ) == first_body

        canonical.write_text("# Shared\n\nChanged once for every Hand.\n", encoding="utf-8")
        assert stale_outputs(provider_root=provider, output_root=output)
        write_bundles(provider_root=provider, output_root=output)
        assert "Changed once for every Hand." in (
            output / "first" / "INSTRUCTIONS.md"
        ).read_text(encoding="utf-8")
        assert "Changed once for every Hand." in (
            output / "second" / "INSTRUCTIONS.md"
        ).read_text(encoding="utf-8")

        # A declaration-local instruction file would recreate a second truth.
        duplicate = first / "AGENTS.md"
        duplicate.write_text("shadow rules\n", encoding="utf-8")
        try:
            compile_bundles(provider_root=provider, output_root=output)
        except MaterializationError as error:
            assert "duplicates provider instructions" in str(error)
        else:
            raise AssertionError("declaration-local instructions were accepted")

    print("Omnigent Agent materialization: discovery, single source and stale gate pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Pure contract tests for the Distribution-owned squad policy."""
import sys
from pathlib import Path

LIB = Path(__file__).resolve().parents[1] / "lifecycle" / "claude_code" / "lib"
sys.path.insert(0, str(LIB))
import squad_policy as policy  # noqa: E402


def check(label, condition):
    print(("  ✓ " if condition else "  ✗ ") + label)
    if not condition:
        raise AssertionError(label)


def decision(kind, name, enabled, managed):
    return policy.decide(policy.ResourceRef(kind, name), enabled, managed).decision


def main():
    managed = {
        "profile": {"dev", "qa"}, "mcp": {"a-browser", "a-cu"},
        "skill": {"software-development", "build-smoke"},
    }
    check("non-OC resources pass through",
          decision("mcp", "brain-mcp", {}, managed) == policy.ALLOW)
    check("enabled profiles pass",
          decision("profile", "dev", {"profiles": ["dev"]}, managed) == policy.ALLOW)
    check("strict profile set denies absent resources",
          decision("profile", "qa", {"profiles": ["dev"]}, managed) == policy.DENY)
    check("strict MCP set denies when empty",
          decision("mcp", "a-browser", {}, managed) == policy.DENY)
    check("skills pass before adoption",
          decision("skill", "software-development", {}, managed) == policy.ALLOW)
    check("skills deny absent resources after adoption",
          decision("skill", "software-development", {"skills": ["build-smoke"]}, managed)
          == policy.DENY)
    check("plugins are not runtime gated",
          decision("cc-plugin", "superpowers/superpowers", {}, managed) == policy.ALLOW)
    check("kind mapping is complete",
          set(policy.KIND_TO_KEY) == {"profile", "skill", "mcp", "cc-plugin"})
    print("Distribution squad policy selftest: all green")


if __name__ == "__main__":
    main()

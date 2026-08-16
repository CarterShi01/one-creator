"""Load Distribution-owned entrypoint specs and their logical requirements."""
from __future__ import annotations

from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parent / "specs"


def load_all(root: Path = ROOT) -> tuple[dict[str, object], ...]:
    specs = tuple(load(path) for path in sorted(root.glob("*.md")))
    refs = [item["ref"] for item in specs]
    if len(refs) != len(set(refs)):
        raise ValueError("duplicate entrypoint ref")
    return specs


def load(path: Path) -> dict[str, object]:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        raise ValueError(f"entrypoint has no frontmatter: {path}")
    try:
        header, body = text[4:].split("\n---\n", 1)
    except ValueError as exc:
        raise ValueError(f"entrypoint frontmatter is not closed: {path}") from exc
    native = yaml.safe_load(header) or {}
    oc = native.get("oc") or {}
    name = path.stem
    if oc.get("schema") != "oc.entrypoint/1":
        raise ValueError(f"entrypoint has unsupported OC schema: {path}")
    if oc.get("ref") != f"entrypoint://oc/{name}":
        raise ValueError(f"entrypoint ref/name mismatch: {path}")
    description = " ".join(str(native.get("description") or "").split())
    if not description or len(description) > 180:
        raise ValueError(f"entrypoint discovery description is not short: {path}")
    requirements = oc.get("requirements") or {}
    groups = {}
    for group in ("profiles", "operations", "resources"):
        values = tuple(str(item) for item in requirements.get(group) or ())
        if len(values) != len(set(values)) or any("://" not in item for item in values):
            raise ValueError(f"invalid entrypoint {group}: {path}")
        groups[group] = values
    if not body.strip():
        raise ValueError(f"entrypoint body is empty: {path}")
    return {
        "ref": str(oc["ref"]),
        "name": name,
        "discovery_description": description,
        "argument_hint": str(native.get("argument-hint") or ""),
        "body": body.rstrip() + "\n",
        **groups,
    }


__all__ = ["ROOT", "load", "load_all"]

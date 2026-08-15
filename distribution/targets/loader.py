"""Read and validate Distribution-owned Hand target descriptors."""
from __future__ import annotations

from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parent
FEATURE_VALUES = {"native", "emulated", "unsupported"}


def load(target: str) -> dict[str, object]:
    path = ROOT / f"{target}.yaml"
    if not path.is_file():
        raise ValueError(f"unknown Distribution target: {target}")
    document = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if document.get("schema") != "oc.target/1" or document.get("target") != target:
        raise ValueError(f"invalid target descriptor: {path}")
    features = document.get("features") or {}
    missing = [key for key in ("profiles", "skills", "mcp", "commands", "hooks")
               if features.get(key) not in FEATURE_VALUES]
    if missing:
        raise ValueError(f"target {target} has invalid features: {missing}")
    return document


def all_targets() -> dict[str, dict[str, object]]:
    return {path.stem: load(path.stem) for path in sorted(ROOT.glob("*.yaml"))}


__all__ = ["all_targets", "load"]

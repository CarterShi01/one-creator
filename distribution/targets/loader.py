"""Read and validate Distribution-owned Hand target descriptors."""
from __future__ import annotations

from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parent
FEATURE_VALUES = {"native", "emulated", "unsupported"}
CAPABILITIES = (
    "profile_discovery", "profile_body_load", "skill_body_load",
    "entrypoint_discovery", "entrypoint_body_load", "mcp_registration",
    "mcp_operation_filter", "mcp_schema_defer", "session_refresh",
    "lifecycle_bindings", "human_status", "usage_receipt",
)


def load(target: str) -> dict[str, object]:
    path = ROOT / f"{target}.yaml"
    if not path.is_file():
        raise ValueError(f"unknown Distribution target: {target}")
    document = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if document.get("schema") != "oc.target/2" or document.get("target") != target:
        raise ValueError(f"invalid target descriptor: {path}")
    features = document.get("capabilities") or {}
    missing = [key for key in CAPABILITIES if features.get(key) not in FEATURE_VALUES]
    if missing:
        raise ValueError(f"target {target} has invalid capabilities: {missing}")
    adapters = document.get("adapters") or {}
    missing_adapters = [key for key, value in features.items()
                        if value == "emulated" and not adapters.get(key)]
    if missing_adapters:
        raise ValueError(f"target {target} has unnamed emulations: {missing_adapters}")
    return document


def all_targets() -> dict[str, dict[str, object]]:
    return {path.stem: load(path.stem) for path in sorted(ROOT.glob("*.yaml"))}


__all__ = ["CAPABILITIES", "all_targets", "load"]

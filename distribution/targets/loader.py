"""Read and validate Distribution-owned Hand target descriptors."""
from __future__ import annotations

from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parent
FEATURE_VALUES = {"native", "emulated", "unsupported"}
UNINSTALL_ROOTS = {"install_root", "hand_home", "project"}
# Credential files are the one thing removal may never claim, whatever a
# descriptor says. Naming them here makes the red line a parse error rather
# than a code review someone has to remember.
CREDENTIAL_NAMES = {".credentials.json", "auth.json", ".claude.json", "config.toml"}
# The bootstrap installer only needs to register the live oc_app endpoint and
# wire host-native lifecycle hooks. The agent interface (profiles, commands,
# skills, operation filtering, disclosure) is served live by oc_app over MCP and
# is no longer a target capability distribution compiles against.
CAPABILITIES = ("mcp_registration", "lifecycle_bindings")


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
    validate_uninstall(target, document.get("uninstall") or {})
    return document


def validate_uninstall(target: str, section: dict) -> list[dict]:
    """Runtime paths are removal's declaration; a bad one must fail at load."""
    entries = section.get("runtime_paths")
    if entries is None:
        raise ValueError(f"target {target} declares no uninstall.runtime_paths")
    if not isinstance(entries, list):
        raise ValueError(f"target {target} has a non-list uninstall.runtime_paths")
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError(f"target {target} has a non-mapping runtime path: {entry!r}")
        unknown = set(entry) - {"root", "path", "why", "shared"}
        if unknown:
            raise ValueError(f"target {target} runtime path has unknown keys: {sorted(unknown)}")
        if entry.get("root") not in UNINSTALL_ROOTS:
            raise ValueError(f"target {target} runtime path has unknown root: {entry.get('root')!r}")
        path = entry.get("path")
        if not isinstance(path, str) or not path or path.startswith("/") or ".." in Path(path).parts:
            raise ValueError(f"target {target} has an unsafe runtime path: {path!r}")
        if Path(path).name in CREDENTIAL_NAMES:
            raise ValueError(f"target {target} runtime path claims a credential file: {path}")
        if not entry.get("why"):
            raise ValueError(f"target {target} runtime path {path} carries no reason")
    return entries


def all_targets(*, include_mock: bool = False) -> dict[str, dict[str, object]]:
    """Product defaults exclude mock-native adapters; explicit load remains compatible."""
    return {path.stem: load(path.stem) for path in sorted(ROOT.glob("*.yaml"))
            if include_mock or path.stem != "hermes"}


__all__ = ["CAPABILITIES", "UNINSTALL_ROOTS", "all_targets", "load", "validate_uninstall"]

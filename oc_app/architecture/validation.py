"""Release-time gates for the independent architecture dataset."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
from typing import Any

from .sources import BY_KEY, CONTRACTS, NODE_SOURCE_KEYS


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RUNTIME_MANIFEST = REPOSITORY_ROOT / ".gen/oc-app-capability-manifest.v2.json"
FORBIDDEN_ROOTS = {
    "external", "operations", "distribution", "storage", "runner", "cockpit", "hermes",
}


def _source_path(root: Path, source: str) -> Path:
    """Resolve stable disclosure authorities without publishing retired names.

    ADR identifiers are durable while their descriptive filenames may contain
    historical provider names that are deliberately excluded from a runtime
    product.  Generation still proves that exactly one repository ADR owns the
    identifier.
    """

    if not source.startswith("adr://"):
        return root / source
    identifier = source.removeprefix("adr://")
    if not re.fullmatch(r"[0-9]{4}", identifier):
        raise ValueError(f"Invalid Architecture ADR source: {source}")
    matches = sorted((root / "docs" / "adr").glob(f"{identifier}-*.md"))
    if len(matches) != 1:
        raise ValueError(
            f"Architecture ADR source must resolve exactly once: {source} -> {len(matches)}"
        )
    return matches[0]


def _runtime_refs(path: Path) -> set[str]:
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"Architecture runtime manifest is unreadable: {path}") from error
    if manifest.get("schema") != "oc.mcp-client-manifest/2":
        raise ValueError("Architecture differential gate requires manifest schema v2")
    return {
        str(item.get("contexture_ref"))
        for item in manifest.get("operations", ())
        if item.get("contexture_ref")
    }


def validate_architecture(
    compiled: Any,
    *,
    repository_root: Path | None = None,
    runtime_manifest: Path | None = None,
) -> None:
    """Fail closed on missing authority, drift, execution, or directory Roles."""

    root = (repository_root or REPOSITORY_ROOT).resolve()
    manifest_path = runtime_manifest or root / ".gen/oc-app-capability-manifest.v2.json"
    refs = {ref for ref, _node in compiled.index.walk()}
    if compiled.index.is_bound:
        raise ValueError("Architecture must compile to an unbound Index")
    if set(NODE_SOURCE_KEYS) != refs:
        missing = sorted(refs - set(NODE_SOURCE_KEYS))
        stale = sorted(set(NODE_SOURCE_KEYS) - refs)
        raise ValueError(f"Architecture node/source coverage differs: missing={missing}, stale={stale}")
    if {item.split("/", 1)[0] for item in refs} & FORBIDDEN_ROOTS:
        raise ValueError("A directory-derived top-level Architecture Role returned")

    runtime_refs = _runtime_refs(Path(manifest_path))
    for contract in CONTRACTS:
        if contract.key not in BY_KEY:
            raise ValueError(f"Unknown Architecture source contract: {contract.key}")
        source = _source_path(root, contract.source)
        if not source.is_file():
            raise ValueError(f"Architecture source disappeared: {contract.key} -> {source}")
        absent = sorted(set(contract.runtime_refs) - runtime_refs)
        if absent:
            raise ValueError(
                f"Architecture source {contract.key!r} drifted from Runtime manifest: {absent}"
            )
    for ref, keys in NODE_SOURCE_KEYS.items():
        unknown = sorted(set(keys) - set(BY_KEY))
        if unknown:
            raise ValueError(f"Architecture node {ref!r} has unknown source keys: {unknown}")


def architecture_digest(compiled: Any) -> str:
    """Canonical digest proving deterministic independent compilation."""

    nodes = []
    for ref, node in compiled.index.walk():
        nodes.append({
            "ref": ref,
            "kind": node.kind,
            "name": node.name,
            "description": node.description,
            "uses": list(node.uses),
            "sources": list(NODE_SOURCE_KEYS[ref]),
        })
    body = json.dumps(nodes, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(body.encode("utf-8")).hexdigest()


__all__ = [
    "DEFAULT_RUNTIME_MANIFEST",
    "FORBIDDEN_ROOTS",
    "architecture_digest",
    "validate_architecture",
]

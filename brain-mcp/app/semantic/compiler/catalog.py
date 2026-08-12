"""Load, validate, and deterministically build the core semantic package."""
from __future__ import annotations

import hashlib
import json
import os
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence, Tuple

import yaml

from model import validate_card, validate_catalog

SEMANTIC_ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = SEMANTIC_ROOT.parents[2]
CARDS_ROOT = SEMANTIC_ROOT / "cards"
GEN_ROOT = SEMANTIC_ROOT / "dist"
CORE_PATH = GEN_ROOT / "cockpit-core.v1.json"
COVERAGE_PATH = GEN_ROOT / "coverage.json"
README_PATH = REPO_ROOT / "docs" / "handbook" / "README.md"
INDEX_START = "<!-- HANDBOOK-INDEX:START -->"
INDEX_END = "<!-- HANDBOOK-INDEX:END -->"

# The panel ships its own copy of the package so a cockpit release can explain the
# system without reaching the private plane. That copy self-verifies
# `contentHash(cards) == content_sha256` at load time -- but that only proves
# TRANSPORT INTEGRITY, never SOURCE SYNC: a stale copy passes every gate. It did once:
# the shipped copy still pointed at `context/core/carriers.yaml` and
# `context/core/genres.yaml`, both removed when the context registry was consolidated,
# and disagreed with the source on one card's deployment_status. So the copy is
# declared a generated artifact here, which makes staleness a drift failure instead
# of a silent lie to whoever asks the cockpit what this system is.
COCKPIT_CORE_REL = Path("panel") / "resources" / "semantic" / "core.v1.json"


def cockpit_root() -> Path | None:
    """Locate the cockpit checkout, or None when it is not on this disk.

    Supports both layouts so the repo merge does not need to touch this file:
    merged (`<repo>/cockpit/`) is preferred, split (`<repo>/../oc-cockpit/`) is legacy.
    """
    override = os.environ.get("OC_COCKPIT_ROOT")
    candidates = [Path(override)] if override else [REPO_ROOT / "cockpit", REPO_ROOT.parent / "oc-cockpit"]
    for candidate in candidates:
        if (candidate / COCKPIT_CORE_REL).parent.is_dir():
            return candidate.resolve()
    return None


class CatalogError(RuntimeError):
    pass


def _normalize(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _normalize(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_normalize(item) for item in value]
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return value


def load_cards(cards_root: Path = CARDS_ROOT) -> Tuple[List[Dict[str, Any]], List[str]]:
    cards: List[Dict[str, Any]] = []
    errors: List[str] = []
    for path in sorted(cards_root.rglob("*.yaml")):
        try:
            raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        except Exception as exc:
            errors.append(f"{path.relative_to(REPO_ROOT)}: YAML parse failed: {exc}")
            continue
        if not isinstance(raw, dict):
            errors.append(f"{path.relative_to(REPO_ROOT)}: card must be one YAML object")
            continue
        card = _normalize(raw)
        local_errors = validate_card(card, source_path=path)
        errors.extend(f"{path.relative_to(REPO_ROOT)}: {error}" for error in local_errors)
        cards.append(card)
    cards.sort(key=lambda item: item.get("id", ""))
    errors.extend(validate_catalog(cards, REPO_ROOT))
    return cards, errors


def _canonical(cards: Sequence[Mapping[str, Any]]) -> bytes:
    return json.dumps(cards, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def build_documents(cards: Sequence[Mapping[str, Any]]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    digest = hashlib.sha256(_canonical(cards)).hexdigest()
    package = {
        "schema_version": 1,
        "package": "one-creator-core",
        "source_repo": "one-creator",
        "source_revision": f"sha256:{digest}",
        "content_sha256": digest,
        "cards": list(cards),
    }
    coverage = {
        "schema_version": 1,
        "content_sha256": digest,
        "total": len(cards),
        "by_kind": dict(sorted(Counter(str(card["kind"]) for card in cards).items())),
        "by_domain": dict(sorted(Counter(str(card["domain"]) for card in cards).items())),
        "by_implementation_status": dict(sorted(Counter(str(card["implementation_status"]) for card in cards).items())),
        "by_deployment_status": dict(sorted(Counter(str(card["deployment_status"]) for card in cards).items())),
    }
    return package, coverage


def json_text(document: Mapping[str, Any]) -> str:
    return json.dumps(document, ensure_ascii=False, sort_keys=True, indent=2) + "\n"


def index_text(cards: Sequence[Mapping[str, Any]]) -> str:
    lines = ["| ID | 类型 | 摘要 | 实现 | 部署 |", "|---|---|---|---|---|"]
    for card in cards:
        summary = str(card["summary"]).replace("|", "\\|").replace("\n", " ")
        lines.append(
            f"| `{card['id']}` | {card['kind']} | {summary} | "
            f"{card['implementation_status']} | {card['deployment_status']} |"
        )
    return "\n".join(lines)


def readme_text(cards: Sequence[Mapping[str, Any]]) -> str:
    current = README_PATH.read_text(encoding="utf-8")
    start = current.index(INDEX_START) + len(INDEX_START)
    end = current.index(INDEX_END)
    return current[:start] + "\n" + index_text(cards) + "\n" + current[end:]


def _disk_text(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\n", os.linesep)


def _write(path: Path, text: str, *, lf_only: bool = False) -> None:
    """Write one generated artifact.

    `lf_only` exists for artifacts that live in the cockpit tree: that repo mandates LF
    via `.gitattributes`, because overwrite-push + force-with-lease requires identical
    content to produce identical bytes. Writing os.linesep there makes `git add` fatal on
    a Windows dev machine -- a trap that repo's .gitattributes records having already hit.
    """
    body = text.replace("\r\n", "\n")
    if not lf_only:
        body = body.replace("\n", os.linesep)
    with path.open("w", encoding="utf-8", newline="") as stream:
        stream.write(body)


def _same(path: Path, expected: str) -> bool:
    if not path.is_file():
        return False
    actual = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    return actual == expected.replace("\r\n", "\n")


def write_or_check(check: bool = False) -> List[Path]:
    cards, errors = load_cards()
    if errors:
        raise CatalogError("\n".join(errors))
    package, coverage = build_documents(cards)
    core_text = json_text(package)
    outputs = {
        CORE_PATH: core_text,
        COVERAGE_PATH: json_text(coverage),
        README_PATH: readme_text(cards),
    }
    root = cockpit_root()
    lf_only: set[Path] = set()
    if root is None:
        # Not a pass. We simply cannot assert about a tree that is not on this disk --
        # say so loudly, because a silent skip here reads exactly like a green check.
        print(
            "SKIP cockpit core copy not checked: no cockpit checkout found "
            "(set OC_COCKPIT_ROOT, or run where <repo>/cockpit or ../oc-cockpit exists)",
            file=sys.stderr,
        )
    else:
        copy_path = root / COCKPIT_CORE_REL
        outputs[copy_path] = core_text
        lf_only.add(copy_path)
    drift = [path for path, text in outputs.items() if not _same(path, text)]
    if check:
        return drift
    GEN_ROOT.mkdir(parents=True, exist_ok=True)
    for path, text in outputs.items():
        _write(path, text, lf_only=path in lf_only)
    return drift

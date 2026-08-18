"""Semantic Card v1 constants and pure validation."""
from __future__ import annotations

import datetime
import json
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Sequence

KINDS = frozenset({"concept", "surface", "action", "trace"})
# Kept identical to the enum in `../schema/semantic-card.schema.json`. Two copies
# of one closed set is one too many, but the schema is what an editor validates
# against and this is what the compiler enforces; whoever adds a domain must add
# it in both, and `tests/selftest_handbook.py` fails until they do.
DOMAINS = frozenset({"goal", "project", "task", "team", "infra", "activity",
                     "cockpit", "memory", "context", "system"})
IMPLEMENTATION_STATUSES = frozenset({"designed", "implemented", "verified", "deprecated", "unknown"})
DEPLOYMENT_STATUSES = frozenset({"not_deployed", "partial", "deployed", "unknown"})
AUDIENCES = frozenset({"founder", "partner"})
EXPOSURES = frozenset({"public", "scoped", "private"})
EFFECTS = frozenset({"explain", "navigate", "read", "draft", "write", "execute"})
CONFIRMATIONS = frozenset({"none", "run_consent", "draft_confirmation"})
CARD_ID_RE = re.compile(r"^(concept|surface|action|trace)\.[a-z0-9][a-z0-9._-]*$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
FORBIDDEN_TEXT_RE = re.compile(
    r"(?:api[_-]?key|password|cookie|bearer\s+[a-z0-9]|"
    r"[a-z]:\\users\\|/home/[^/\s]+/|/root/)", re.IGNORECASE)
REQUIRED = (
    "schema_version", "id", "kind", "title", "summary", "domain",
    "implementation_status", "deployment_status", "audiences", "exposure",
    "source_refs", "last_reconciled",
)


def _strings(value: Any, field: str, *, nonempty: bool = False) -> List[str]:
    if not isinstance(value, list) or any(not isinstance(item, str) or not item.strip() for item in value):
        return [f"{field} must be a list of non-empty strings"]
    if nonempty and not value:
        return [f"{field} must not be empty"]
    if len(set(value)) != len(value):
        return [f"{field} must not contain duplicates"]
    return []


def _mapping(value: Any, field: str) -> List[str]:
    return [] if isinstance(value, dict) else [f"{field} must be an object"]


def validate_card(card: Mapping[str, Any], *, source_path: Path | None = None) -> List[str]:
    errors: List[str] = []
    for field in REQUIRED:
        if field not in card:
            errors.append(f"missing required field: {field}")

    if card.get("schema_version") != 1:
        errors.append("schema_version must equal 1")
    forbidden_payload_fields = sorted(set(card) & {"body", "content", "prompt", "raw"})
    if forbidden_payload_fields:
        errors.append(f"static card cannot contain dynamic body fields: {forbidden_payload_fields}")
    card_id = card.get("id")
    if not isinstance(card_id, str) or not CARD_ID_RE.fullmatch(card_id):
        errors.append("id has invalid shape")
    elif source_path is not None and source_path.stem != card_id:
        errors.append(f"filename must be {card_id}.yaml")
    kind = card.get("kind")
    if kind not in KINDS:
        errors.append(f"kind must be one of {sorted(KINDS)}")
    elif isinstance(card_id, str) and not card_id.startswith(kind + "."):
        errors.append("id prefix must match kind")
    if card.get("domain") not in DOMAINS:
        errors.append(f"domain must be one of {sorted(DOMAINS)}")
    if card.get("implementation_status") not in IMPLEMENTATION_STATUSES:
        errors.append("implementation_status is invalid")
    if card.get("deployment_status") not in DEPLOYMENT_STATUSES:
        errors.append("deployment_status is invalid")
    if card.get("exposure") not in EXPOSURES:
        errors.append("exposure is invalid")
    for field in ("title", "summary"):
        if not isinstance(card.get(field), str) or not str(card.get(field)).strip():
            errors.append(f"{field} must be a non-empty string")
    if isinstance(card.get("summary"), str) and len(card["summary"].encode("utf-8")) > 500:
        errors.append("summary exceeds 500 UTF-8 bytes")
    for field in ("audiences", "source_refs"):
        errors.extend(_strings(card.get(field), field, nonempty=True))
    for field in ("aliases", "tags", "deployment_evidence", "inspect_refs", "operate_refs"):
        if field in card:
            errors.extend(_strings(card[field], field))
    if isinstance(card.get("audiences"), list):
        unknown = sorted(set(card["audiences"]) - AUDIENCES)
        if unknown:
            errors.append(f"audiences contains unknown values: {unknown}")
        if card.get("exposure") == "private" and "partner" in card["audiences"]:
            errors.append("private card cannot include partner audience")
    if card.get("deployment_status") in {"partial", "deployed"}:
        if not isinstance(card.get("deployment_evidence"), list) or not card["deployment_evidence"]:
            errors.append("partial/deployed card requires deployment_evidence")
    if not isinstance(card.get("last_reconciled"), str) or not DATE_RE.fullmatch(card["last_reconciled"]):
        errors.append("last_reconciled must be YYYY-MM-DD")
    else:
        try:
            datetime.date.fromisoformat(card["last_reconciled"])
        except ValueError:
            errors.append("last_reconciled is not a real date")
    if "relations" in card:
        errors.extend(_mapping(card["relations"], "relations"))
        if isinstance(card["relations"], dict):
            for name, refs in card["relations"].items():
                errors.extend(_strings(refs, f"relations.{name}"))

    if kind == "concept":
        if not isinstance(card.get("meaning"), str) or not card["meaning"].strip():
            errors.append("concept requires meaning")
        if "not" in card:
            errors.extend(_strings(card["not"], "not"))
    elif kind == "surface":
        if not isinstance(card.get("purpose"), str) or not card["purpose"].strip():
            errors.append("surface requires purpose")
        for field in ("objects", "actions"):
            if field in card:
                errors.extend(_strings(card[field], field))
    elif kind == "action":
        if card.get("effect") not in EFFECTS:
            errors.append("action effect is invalid")
        if card.get("confirmation") not in CONFIRMATIONS:
            errors.append("action confirmation is invalid")
        for field in ("permissions", "executor", "success_predicate"):
            errors.extend(_mapping(card.get(field), field))
    elif kind == "trace":
        for field in ("entry", "authority"):
            if not isinstance(card.get(field), str) or not card[field].strip():
                errors.append(f"trace requires {field}")
        errors.extend(_strings(card.get("steps"), "steps", nonempty=True))

    encoded = json.dumps(card, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    if len(encoded) > 12 * 1024:
        errors.append("card exceeds 12 KiB")
    if FORBIDDEN_TEXT_RE.search(encoded.decode("utf-8")):
        errors.append("card contains a credential-like key or private absolute path")
    return errors


def validate_catalog(cards: Sequence[Mapping[str, Any]], repo_root: Path) -> List[str]:
    errors: List[str] = []
    ids: Dict[str, Mapping[str, Any]] = {}
    for card in cards:
        card_id = str(card.get("id", "<missing>"))
        if card_id in ids:
            errors.append(f"{card_id}: duplicate id")
        ids[card_id] = card
        for ref in card.get("source_refs", []) or []:
            candidate = (repo_root / ref).resolve()
            try:
                candidate.relative_to(repo_root.resolve())
            except ValueError:
                errors.append(f"{card_id}: source_ref escapes repository: {ref}")
                continue
            if not candidate.is_file():
                errors.append(f"{card_id}: source_ref does not exist: {ref}")
        for ref in card.get("deployment_evidence", []) or []:
            candidate = (repo_root / ref).resolve()
            if not candidate.is_file():
                errors.append(f"{card_id}: deployment evidence does not exist: {ref}")

    for card in cards:
        card_id = str(card.get("id", "<missing>"))
        relation_targets: Iterable[str] = (
            target
            for refs in (card.get("relations", {}) or {}).values()
            for target in refs
        )
        for target in relation_targets:
            if target not in ids:
                errors.append(f"{card_id}: relation target does not exist: {target}")
        for target in card.get("objects", []) or []:
            if target not in ids:
                errors.append(f"{card_id}: object card does not exist: {target}")
        for target in card.get("actions", []) or []:
            if target not in ids:
                errors.append(f"{card_id}: action card does not exist: {target}")

    graph = {
        card_id: list((card.get("relations", {}) or {}).get("depends_on", []))
        for card_id, card in ids.items()
    }
    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(node: str) -> None:
        if node in visiting:
            errors.append(f"{node}: depends_on cycle")
            return
        if node in visited:
            return
        visiting.add(node)
        for target in graph.get(node, []):
            visit(target)
        visiting.remove(node)
        visited.add(node)

    for card_id in sorted(graph):
        visit(card_id)
    return errors

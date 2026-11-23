"""Managed surface selection: the static Contexture-Select semantics on the graph.

A selector is an exact node path (``team/dev``) or a direct-children pattern
(``team/*``, ``*`` for all roots); each match contributes its whole subtree.
The token claim ``contexture_select`` is the principal's ceiling; a request's
``Contexture-Select`` header may only attenuate it. Unknown selectors fail
closed, as in the static gateway.

Selectors written before the module consolidation (ADR 0169) name roots and
paths that moved. Issued tokens and old clients may still carry them, so both
the claim and the header go through ``SELECTOR_ALIASES`` first; the aliases
never appear in the disclosed tree.
"""

from __future__ import annotations

from collections.abc import Iterable

from contexture.core.graph.errors import GraphError

SELECT_HEADER = "contexture-select"
LEGACY_HEADER = "contexture-roots"
MAX_SELECTORS = 128

#: Old selector prefix -> the path it became; ``None`` drops the selector (the
#: node is gone). The longest matching prefix wins, on whole path segments, and
#: the rest of the selector is kept: ``resident/providers/list`` becomes
#: ``automation/reports/providers/list``. Shared with ``hosts/service/mcp.py``.
SELECTOR_ALIASES: dict[str, str | None] = {
    "information": "automation/sources",
    "resident": "automation/reports",
    "resident/automations": "automation/reports",
    **{f"automation/{name}": f"automation/inbox/{name}" for name in (
        "list-messages", "get-message", "mark-message-read", "snooze-message",
        "acknowledge-message")},
    "reconciliation": "agent",
    "reconciliation/list-sources": "agent/list-session-targets",
    "reconciliation/list-sessions": "agent/list-sessions",
    "reconciliation/get-reconciliation": "agent/get-session",
    "reconciliation/request-reconciliation": "agent/submit-session",
    "reconciliation/decide-reconciliation": "agent/decide-session",
    "reconciliation/resume-reconciliation": "agent/resume-session",
    "team/ops": "team",
    "team/ops/inspect": "team",
    "team/ops/govern": "team",
    "audit": None,
}


def alias_selector(selector: str) -> str | None:
    """The current spelling of one selector; ``None`` when it named a removed node."""
    selector = selector.strip()
    for prefix in sorted(SELECTOR_ALIASES, key=len, reverse=True):
        if selector == prefix or selector.startswith(prefix + "/"):
            target = SELECTOR_ALIASES[prefix]
            if target is None:
                return None
            return target + selector[len(prefix):]
    return selector


def alias_selectors(selectors: Iterable[str]) -> list[str]:
    """Rewrite old selectors in order, dropping those that named removed nodes.

    A non-empty list whose every selector was dropped fails closed.
    """
    given = list(selectors)
    result: list[str] = []
    for selector in given:
        aliased = alias_selector(selector)
        if aliased is not None and aliased not in result:
            result.append(aliased)
    if given and not result:
        raise GraphError("permission_denied", "Unknown Contexture selector")
    return result


def _paths(definition) -> dict[str, str]:
    paths: dict[str, str] = {}
    pending = [(root.node_id, "") for root in definition.roots]
    while pending:
        identity, parent = pending.pop()
        node = definition.nodes[identity]
        ref = parent + "/" + node.name if parent else node.name
        paths[ref] = identity
        if node.members:
            pending.extend((child, ref) for _, _, child in node.members.placements())
    return paths


def anchors(definition, selectors: Iterable[str]) -> frozenset[str]:
    """Node IDs of the subtree roots named by ``selectors`` (fail closed)."""
    paths = _paths(definition)
    result: set[str] = set()
    for selector in alias_selectors(selectors):
        segments = selector.split("/")
        if not selector or any(not part for part in segments) or (
                "*" in selector and not (selector == "*" or (selector.endswith("/*") and "*" not in selector[:-2]))):
            raise GraphError("permission_denied", "Invalid Contexture selector")
        if selector == "*":
            matches = [identity for ref, identity in paths.items() if "/" not in ref]
        elif selector.endswith("/*"):
            prefix = selector[:-1]
            matches = [identity for ref, identity in paths.items()
                       if ref.startswith(prefix) and "/" not in ref[len(prefix):]]
        else:
            matches = [paths[selector]] if selector in paths else []
        if not matches:
            raise GraphError("permission_denied", "Unknown Contexture selector")
        result.update(matches)
    return frozenset(result)


def subtree_ids(definition, roots: frozenset[str]) -> frozenset[str]:
    selected: set[str] = set()
    pending = list(roots)
    while pending:
        identity = pending.pop()
        if identity in selected:
            continue
        selected.add(identity)
        node = definition.nodes[identity]
        if node.members:
            pending.extend(child for _, _, child in node.members.placements())
    return frozenset(selected)


def principal_ceiling(definition, principal) -> frozenset[str] | None:
    """Node IDs a principal may ever route to; ``None`` = whole graph."""
    claim = None if principal is None else principal.claims.get("contexture_select")
    if claim is None:
        return None
    if not isinstance(claim, (list, tuple)) or not claim or not all(isinstance(s, str) for s in claim):
        raise GraphError("permission_denied", "contexture_select claim must be a non-empty list")
    return subtree_ids(definition, anchors(definition, claim))


def header_selectors(headers) -> list[str] | None:
    raw = headers.get(SELECT_HEADER) if headers is not None else None
    legacy = headers.get(LEGACY_HEADER) if headers is not None else None
    if raw is not None and legacy is not None:
        raise GraphError("permission_denied", "Send either Contexture-Select or Contexture-Roots")
    raw = raw if raw is not None else legacy
    if raw is None:
        return None
    parts = [part.strip() for part in raw.split(",")]
    if len(raw) > 4096 or len(parts) > MAX_SELECTORS:
        raise GraphError("permission_denied", "Contexture-Select exceeds its limits")
    return parts


__all__ = ["SELECTOR_ALIASES", "alias_selector", "alias_selectors", "anchors", "header_selectors",
           "principal_ceiling", "subtree_ids"]

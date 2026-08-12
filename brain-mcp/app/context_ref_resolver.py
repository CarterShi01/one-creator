"""Context ref parsing boundary for runtime readers.

Adds subject/root/branch semantics on top of existing URI refs.  This
module keeps that attribution in one place while preserving the old reader
behaviour: syntax errors and authorization failures are still handled by the
scheme handlers and surface as the same `not_found` shape.

`subject` is no longer hardcoded here; it's read instead from the declaration side's
  `context/api.py::subject_for_ref()`, which derives it from each `domain.yaml`'s `carriers[]`. This
  used to keep its own scheme-to-subject mapping, which was a second source of truth for the same
  axis (the same class of violation as memory's earlier dual-track problem).

  Closing that gap caught a real bug the hardcoded mapping had been carrying: `memory://<project>` is
  an equivalent shorthand for project memory (per `context/api.py::_MEMORY_SHORTHAND`, and the
  registry's `project-memory` template description says the same thing), but the old code judged it
  by `netloc == "project"`, which misclassified the shorthand as `principal`. The derived version
  judges by template instead, so the shorthand and the fully-written form both correctly land on
  `project`.

  When the declaration side is unreachable, this returns `None` (meaning "unknown") rather than
  falling back to a hardcoded guess -- guessing a subject is worse than admitting it isn't known, and
  `None` looks identical to an unregistered scheme, which keeps this fail-closed.
"""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from typing import Callable, Iterable, Optional
from urllib.parse import ParseResult, urlparse

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _declaration_api():
    if _REPO_ROOT not in sys.path:
        sys.path.insert(0, _REPO_ROOT)
    from context import api                      # noqa: PLC0415
    return api


@dataclass(frozen=True)
class ContextRef:
    raw: str
    parsed: ParseResult
    scheme: str
    subject: Optional[str]
    position: str
    root_ref: Optional[str]
    declaration: Optional[dict]


def parse_any(value) -> ContextRef:
    raw = str(value or "").strip()
    parsed = urlparse(raw)
    return ContextRef(
        raw=raw,
        parsed=parsed,
        scheme=parsed.scheme,
        subject=_subject(parsed),
        position=_position(parsed),
        root_ref=_root_ref(parsed),
        declaration=None,
    )


class ContextRefResolver:
    def __init__(self, schemes: Iterable[str] | Callable[[], Iterable[str]],
                 declaration_api=None):
        self._schemes = schemes
        self._declaration_api = declaration_api

    def _scheme_set(self):
        value = self._schemes() if callable(self._schemes) else self._schemes
        return set(value or [])

    def resolve(self, value) -> Optional[ContextRef]:
        ref = parse_any(value)
        if not ref.scheme or ref.scheme not in self._scheme_set():
            return None
        return ContextRef(
            raw=ref.raw,
            parsed=ref.parsed,
            scheme=ref.scheme,
            subject=ref.subject,
            position=ref.position,
            root_ref=ref.root_ref,
            declaration=self._declaration(ref.raw),
        )

    def _declaration(self, raw):
        try:
            api = self._declaration_api() if callable(self._declaration_api) else self._declaration_api
            return api.parse_ref(raw) if api is not None else None
        except Exception:  # noqa: BLE001 - declaration lookup must not change read behaviour
            return None


def _parts(parsed):
    return [part for part in parsed.path.split("/") if part]


def _subject(parsed):
    """Maps a ref to its subject. The only source of truth is the declaration side's `carriers[]`; this module keeps no copy of its own (see the module docstring)."""
    try:
        return _declaration_api().subject_for_ref(parsed.geturl())
    except Exception:      # noqa: BLE001 -- when the declaration side is unreachable, admit "unknown" rather than guess
        return None


def _position(parsed):
    if parsed.scheme == "work":
        return "root" if len(_parts(parsed)) <= 1 else "branch"
    if parsed.scheme == "memory" and parsed.netloc == "global":
        name = (_parts(parsed) or ["MEMORY.md"])[0]
        return "root" if name in {"MEMORY.md", "USER.md"} else "branch"
    return "unknown"


def _root_ref(parsed):
    if parsed.scheme == "work":
        parts = _parts(parsed)
        if parsed.netloc and parts:
            return "work://%s/%s" % (parsed.netloc, parts[0])
    if parsed.scheme == "memory" and parsed.netloc == "project":
        return "memory://global/MEMORY.md"
    return None

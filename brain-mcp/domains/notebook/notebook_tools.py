"""Compatibility façade over the first-class federated Notebook authority.

The injected adapter owns the legacy ``OC_NOTEBOOK_DIR`` external truth; this
domain deliberately retains no second filesystem implementation.
"""

from __future__ import annotations

_SURFACE = None


def configure(surface):
    """Receive the migrated Notebook surface from application composition."""
    global _SURFACE
    _SURFACE = surface


def _surface():
    if _SURFACE is None:
        raise RuntimeError("Notebook surface 未由应用组装层注入")
    return _SURFACE


def _error(call):
    try:
        return call()
    except Exception as error:  # noqa: BLE001 - legacy tools return shaped errors.
        return {"error": str(error)}


def search(query, max_hits=40):
    return _error(lambda: _surface().notebook_search(query, max_hits=max_hits))


def read(relpath, limit=20000):
    return _error(lambda: _surface().notebook_read(relpath, limit=limit))


def list_(limit=300):
    return _error(lambda: _surface().notebook_list(limit=limit))


def capture(note_kind="fleeting", body="", title=None, source_ref=None,
            author=None, inbox_scope="", origin="cockpit",
            context_view=None, context_selection=None):
    return _error(lambda: _surface().notebook_capture(
        note_kind=note_kind, body=body, title=title, source_ref=source_ref,
        author=author, inbox_scope=inbox_scope, origin=origin,
        context_view=context_view, context_selection=context_selection))

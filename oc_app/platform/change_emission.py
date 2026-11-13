"""Best-effort transport observation at a resource owner's committed write."""

from __future__ import annotations

import logging
from .resource_changes import ChangePublisher, Scope

_LOG = logging.getLogger("oc.resource-changes")


def emit_change(publisher: ChangePublisher | None, resource: str, resource_id: str,
                *, outcome: dict | None = None, scope: Scope | None = None) -> None:
    if publisher is None:
        return
    if outcome is not None and (
        outcome.get("changed") is False or outcome.get("deduped") is True
        or outcome.get("replayed") is True or outcome.get("ok") is False
    ):
        return
    try:
        publisher.publish(resource, resource_id, scope=scope)
    except Exception as error:
        _LOG.error("resource_change_publication_failed resource=%s error_type=%s",
                   resource, type(error).__name__)
        publisher.resync()

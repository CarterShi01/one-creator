"""Brain-owned producer for the weekly learning reflux Workflow.

The Provider cron owns only the clock.  Brain reads the Storage-backed pending
queue, creates one fixed Workflow instance per source role, and archives the
queue only after every WorkItem/root graph is durable.  Stable child run ids
make a retry after a partial crash adopt the already-created graphs.
"""
from __future__ import annotations

import hashlib
import json


WORKFLOW = "oc-reflux-reflect-weekly"
MAX_GROUPS = 64
MAX_DIGEST_BYTES = 32768


class RefluxProducerError(ValueError):
    """A bounded producer error safe to return through MCP."""


def _role_key(role):
    raw = str(role or "general").strip() or "general"
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12]
    # The readable prefix is diagnostic only; the hash keeps arbitrary legacy
    # tags from becoming an ambiguous stable run identity.
    safe = "".join(ch if ch.isalnum() or ch in "._-" else "-" for ch in raw.lower())
    safe = safe.strip("-._")[:48] or "general"
    return raw[:128], "%s-%s" % (safe, digest)


def start(run_id, principal, *, reflux_module=None, instantiate_fn=None):
    """Fan out the current pending snapshot into durable Workflow instances."""
    run_id = str(run_id or "").strip()
    if not run_id or len(run_id) > 180:
        raise RefluxProducerError("stable-run-id-required")
    principal = str(principal or "").strip()
    if not principal:
        raise RefluxProducerError("principal-required")

    if reflux_module is None:
        import reflux as reflux_module
    if instantiate_fn is None:
        import workflow_adapter
        instantiate_fn = workflow_adapter.instantiate

    groups = reflux_module.build_digest_by_role()
    if not groups:
        return {"ok": True, "run_id": run_id, "skipped": "no-pending-reflections",
                "groups": 0, "instances": [], "rotated_to": None}
    if not isinstance(groups, dict) or len(groups) > MAX_GROUPS:
        raise RefluxProducerError("too-many-role-groups")

    instances = []
    for role in sorted(groups, key=lambda value: str(value)):
        source_role, key = _role_key(role)
        digest = str(groups[role] or "").strip()
        if not digest:
            continue
        if len(digest.encode("utf-8")) > MAX_DIGEST_BYTES:
            raise RefluxProducerError("digest-too-large:%s" % source_role)
        child_run_id = "%s:%s" % (run_id, key)
        result = instantiate_fn(
            WORKFLOW, child_run_id,
            {"source_role": source_role, "digest": digest}, principal)
        if not isinstance(result, dict) or not result.get("ok"):
            raise RefluxProducerError("workflow-create-failed:%s" % source_role)
        instances.append(result)

    # `_rotate_pending` is recoverable (move to shipped/) and is deliberately
    # last.  If the process dies before here, retry dedupes every stable child.
    rotated = reflux_module._rotate_pending()
    if not rotated:
        raise RefluxProducerError("pending-archive-failed")
    return {
        "ok": True, "run_id": run_id, "groups": len(instances),
        "instances": [{
            "workflow": item.get("workflow"),
            "workitem_id": item.get("workitem_id"),
            "workitem_ref": item.get("workitem_ref"),
            "deduped": bool(item.get("deduped")),
            "request_id": item.get("request_id"),
        } for item in instances],
        "rotated_to": rotated,
        "receipt_digest": "sha256:" + hashlib.sha256(json.dumps(
            instances, ensure_ascii=False, sort_keys=True,
            separators=(",", ":")).encode("utf-8")).hexdigest(),
    }


__all__ = ["RefluxProducerError", "start"]

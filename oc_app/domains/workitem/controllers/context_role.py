"""WorkItem's `context` child Role.

A WorkItem's context is seeded at creation and edited through Host ports (see the
retire_context port), so this child Role exposes the read side only: it compiles
the bounded pack for a receiver and budget.
"""

from __future__ import annotations

from oc_app.context import ContextSpec, make_context_role

from ..use_cases import compile_workitem_context


WORKITEM_CONTEXT_SPEC = ContextSpec(
    domain="workitem",
    fetch=lambda channels, key: channels.workitem_repository.item(key),
    compile_fn=compile_workitem_context,
    write_tool=None,
    key_name="workitem_ref",
)

WorkItemContextRole = make_context_role(WORKITEM_CONTEXT_SPEC)

__all__ = ["WORKITEM_CONTEXT_SPEC", "WorkItemContextRole"]

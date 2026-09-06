"""Task's storage-backed progressive-disclosure Context Role."""

from oc_app.capabilities.context import ContextRole


class TaskContextRole(ContextRole):
    def __init__(self) -> None:
        super().__init__(
            channel="work_api",
            description="Exchange one Task's inputs, continuation notes, findings, and acceptance evidence.",
            instructions=(
                "This Task Context is the execution mailbox already owned by the Task; do not "
                "create another plan, mailbox, memory record, or lifecycle. Start by listing "
                "metadata. Read `brief.md`, then `inherited.md` when present, and only the other "
                "documents needed for this turn. `brief.md` is the fixed Task contract and "
                "`inherited.md` is rebuilt by OC from the findings of direct dependencies; both "
                "are system-managed and must not be edited. Append concise continuation state to "
                "`notes.md` when another turn may need to resume the work. Append durable, "
                "reviewable outputs, decisions, changed refs, and unexpected discoveries to "
                "`findings.md`; direct dependent Tasks inherit this document automatically. "
                "Record evidence against every brief acceptance criterion in `acceptance.md` "
                "before declaring the work complete. Add the exact standalone line "
                "`OC-ACCEPTANCE: PASS` only after every criterion has actually passed; partial "
                "evidence or a blocker must not include that line. Keep Task lifecycle, "
                "dependency DAG, "
                "assignment, and execution selection in the parent Role. Archived Tasks are "
                "read-only."
            ),
        )


__all__ = ["TaskContextRole"]

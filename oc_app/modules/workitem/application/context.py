"""Application ContextPack projection from the typed WorkItem aggregate."""

from __future__ import annotations

from oc_app.kernel import validate_host
from oc_app.platform.invocation.context_pack import channel, compile_pack, sink, source

from ..domain.entities import WorkItem


def compile_workitem_context(item: WorkItem, *, receiver: str = "assistant", budget: int = 12) -> dict:
    validate_host("workitem", item.context.environment)
    project = item.project_ref.removeprefix("project://")
    work_unit = next(binding.ref for binding in item.context.sources
                     if binding.id == "work-unit" and binding.kind == "work-unit" and binding.required
                     and not binding.disabled)
    sources = [
        source("workitem", "workitem", item.ref, "WorkItem facts", "Read before acting", required=True),
        source("work-unit", "work-unit", work_unit, "Work Unit documents", "Read the relevant work document", required=True),
        source("project", "project", item.project_ref, "Owning Project", "Read when project constraints matter"),
    ]
    for goal_ref in item.goal_refs:
        goal = goal_ref.removeprefix("goal://")
        sources.append(source(f"goal-{goal}", "goal", goal_ref, "Related Goal", "Read when alignment matters"))
    sources.append(source("cards", "cards", f"board://{project}/mine", "Card projection", "Read when coordinating execution"))
    for index, ref in enumerate(item.context.environment.explicit_refs):
        sources.append(source(f"explicit-{index}", "explicit", ref, "Explicit instance reference", "Read only when relevant"))
    for binding in item.context.sources:
        if binding.id == "work-unit" or binding.disabled or not binding.ref:
            continue
        sources.append(source(binding.id, binding.kind, binding.ref, "Explicit instance source", "Read only when relevant",
                              required=bool(binding.required), audience=binding.audience or ["assistant"], budget=binding.budget))
    return compile_pack(subject_ref=item.ref, receiver=receiver, budget=budget,
                        guide={"title": "WorkItem context", "text": "Keep the WorkItem and its active Card scope prominent; follow Project and Goal references only when needed."},
                        sources=sources,
                        sinks=[sink("workitem-update", "workitem", "workitem_update",
                                    "Update mutable WorkItem facts", "Write within host CAS"),
                               sink("ledger", "ledger", "workitem_ledger",
                                    "Append concern verdicts", "Write after execution evidence exists")],
                        channels=[channel("execution", "backlog", "Coordinate through the bound Card DAG",
                                          read_via="board://{project}/mine", write_via="workitem_ledger")],
                        instructions=["Treat the WorkItem row as the business-work authority.",
                                      "Treat the active Card scope as the immediate execution boundary.",
                                      "Load Project, Goal, and document bodies only when the task requires them.",
                                      "Do not broaden tool policy, visibility, or mutation rights from context configuration."])


__all__ = ["compile_workitem_context"]

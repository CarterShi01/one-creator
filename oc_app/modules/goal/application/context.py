"""Goal ContextPack and SessionEnvelope application projections."""

from __future__ import annotations

from oc_app.kernel import validate_host
from oc_app.platform.invocation.context_pack import compile_pack, session_envelope, sink, source

from ..domain.entities import Goal


def compile_goal_context(goal: Goal, *, receiver: str = "assistant", budget: int = 12) -> dict:
    validate_host("goal", goal.context.environment)
    sources = [
        source("goal", "goal", f"goal://{goal.slug}", "Goal facts", "Read before changing priorities", required=True),
        source("area", "area", f"area://{goal.area}", "Owning Area facts", "Read when balancing attention"),
        source("projects", "projects", "project://index", "Related Projects", "Read when choosing execution scope"),
        source("workitems", "workitems", f"workitem://index?goal={goal.slug}", "Active WorkItems", "Read when checking current execution"),
    ]
    if "project" in goal.context.environment.memory_scopes:
        sources.append(source("memory", "memory", "memory://project/index", "Selected memory",
                              "Read only when durable prior learning is needed"))
    sources.extend(_explicit_sources(goal.context.environment.explicit_refs, goal.context.sources))
    return compile_pack(subject_ref=f"goal://{goal.slug}", receiver=receiver, budget=budget,
                        guide={"title": "Goal context", "text": "Keep the outcome and success criteria prominent; follow references on demand."},
                        sources=sources,
                        sinks=[sink("goal-update", "goal", "goal_upsert", "Update Goal facts",
                                    "Write only after explicit approval", approval="explicit-human-confirmation")],
                        channels=[],
                        instructions=["Treat the Goal row as the structured authority.",
                                      "Load referenced bodies only when the task requires them.",
                                      "Do not broaden visibility or mutation rights from context configuration."])


def compile_goal_session(goal: Goal, *, receiver: str = "assistant", budget: int = 12,
                         subject_projection: dict | None = None, runtime_policy: dict | None = None) -> dict:
    # The budget ceiling is enforced once in compile_pack; sessions pass through.
    pack = compile_goal_context(goal, receiver=receiver, budget=int(budget))
    return session_envelope(subject=subject_projection or {"ref": f"goal://{goal.slug}"}, context=pack,
                            runtime_policy=runtime_policy)


def _explicit_sources(refs, bindings) -> list[dict]:
    rows = [source(f"explicit-{index}", "explicit", ref, "Explicit instance reference", "Read only when relevant")
            for index, ref in enumerate(refs)]
    for binding in bindings:
        if binding.disabled or not binding.ref:
            continue
        rows.append(source(binding.id, binding.kind, binding.ref, "Explicit instance source", "Read only when relevant",
                           required=bool(binding.required), audience=binding.audience or ["assistant"], budget=binding.budget))
    return rows


__all__ = ["compile_goal_context", "compile_goal_session"]

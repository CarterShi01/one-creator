"""Project ContextPack and SessionEnvelope application projections."""

from __future__ import annotations

from oc_app.kernel import validate_host
from oc_app.platform.invocation.context_pack import compile_pack, session_envelope, sink, source

from ..domain.entities import Project


def compile_project_context(project: Project, *, receiver: str = "assistant", budget: int = 12) -> dict:
    validate_host("project", project.context.environment)
    sources = [source("project", "project", f"project://{project.slug}", "Project facts",
                      "Read before project-scoped work", required=True)]
    if project.components.has("intent"):
        sources.append(source("intent", "project-intent", f"project-intent://{project.slug}/index", "Project Intent",
                              "Read when interpreting scope"))
    if project.components.has("document"):
        sources.append(source("documents", "project-documents", f"repo://{project.slug}/docs", "Project documents",
                              "Read the relevant document type on demand"))
    if project.components.has("memory") and "project" in project.context.environment.memory_scopes:
        sources.append(source("memory", "memory", f"memory://{project.slug}/index", "Project memory",
                              "Read durable learning only when needed"))
    for goal in project.goals or []:
        sources.append(source(f"goal-{goal}", "goal", f"goal://{goal}", "Related Goal",
                              "Read when checking strategic alignment"))
    if project.components.has("workitem"):
        sources.append(source("workitems", "workitems", f"workitem://{project.slug}/index", "Active WorkItems",
                              "Read when checking execution"))
    sources.extend(_explicit_sources(project.context.environment.explicit_refs, project.context.sources))
    return compile_pack(subject_ref=f"project://{project.slug}", receiver=receiver, budget=budget,
                        guide={"title": "Project context", "text": "Start from the Project model, then follow only task-relevant intent, documents, memory, goals, and work."},
                        sources=sources,
                        sinks=[sink("project-update", "project", "project_upsert", "Update Project facts",
                                    "Write only after explicit approval", approval="explicit-human-confirmation")],
                        channels=[],
                        instructions=["Treat the Project row as the structured authority.",
                                      "Keep Git documents as referenced bodies and load only relevant material.",
                                      "Apply owner, membership, and exposure checks before following references."])


def compile_project_session(project: Project, *, receiver: str = "assistant", budget: int = 12,
                            subject_projection: dict | None = None, runtime_policy: dict | None = None) -> dict:
    # The budget ceiling is enforced once in compile_pack; sessions pass through.
    pack = compile_project_context(project, receiver=receiver, budget=int(budget))
    return session_envelope(subject=subject_projection or {"ref": f"project://{project.slug}"}, context=pack,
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


__all__ = ["compile_project_context", "compile_project_session"]

"""Compile Project context from typed host facts and stable resource references.

Document bodies remain in Git and are listed rather than copied into the pack.
"""

from domain import (ContextConfig, ContextGuide, ContextInstructions, ContextInventory,
                    ContextSink, ContextSource, compile_context)
from project.components import ComponentsConfig
from project.model import Project


class ProjectContext:
    target = Project
    resource_template = "project://{project}/context"
    default_sources = (
        ContextSource("project", "project", "project://{project}", "Project facts",
                      "Read before project-scoped work", required=True),
        ContextSource("intent", "project-intent", "project-intent://{project}/index",
                      "Project Intent", "Read when interpreting scope"),
        ContextSource("documents", "project-documents", "repo://{project}/docs",
                      "Project documents", "Read the relevant document type on demand"),
        ContextSource("memory", "memory", "memory://{project}/index", "Project memory",
                      "Read durable learning only when needed"),
        ContextSource("goals", "goals", "goal://index", "Related Goals",
                      "Read when checking strategic alignment"),
        ContextSource("workitems", "workitems", "workitem://{project}/index",
                      "Active WorkItems", "Read when checking execution"),
    )
    default_sinks = (
        ContextSink("project-update", "project", "project_upsert", "Update Project facts",
                    "Write only after explicit approval", approval="explicit-human-confirmation"),
    )
    default_channels = ()

    def guide(self):
        return ContextGuide("Project context", "Start from the Project model, then follow only task-relevant intent, documents, memory, goals, and work.")

    def inventory(self, subject, environment):
        """Compile one project's readable sources.

        Two gates, asked in this order and never merged: a component the project
        does not carry has nothing to offer any receiver, so it is absent before
        the context configuration is consulted at all; what a carried component
        then contributes is the configuration's call. Goals are not gated — they
        are the project's own `goals` field, not a Project-dimension capability
        that a project may decline to have.
        """
        config = ContextConfig.from_mapping(subject.context, host_kind="project")
        components = ComponentsConfig.from_mapping(subject.components)
        slug = subject.key
        sources = [
            ContextSource("project", "project", Project.ref_of(subject.key), "Project facts",
                          "Read before project-scoped work", required=True),
        ]
        if components.has("intent"):
            sources.append(ContextSource("intent", "project-intent",
                                         "project-intent://%s/index" % slug,
                                         "Project Intent", "Read when interpreting scope"))
        if components.has("document"):
            sources.append(ContextSource("documents", "project-documents",
                                         "repo://%s/docs" % slug, "Project documents",
                                         "Read the relevant document type on demand"))
        if components.has("memory") and "project" in config.environment.memory_scopes:
            sources.append(ContextSource("memory", "memory", "memory://%s/index" % slug,
                                         "Project memory", "Read durable learning only when needed"))
        for goal in subject.goals or []:
            sources.append(ContextSource("goal-%s" % goal, "goal", "goal://%s" % goal,
                                         "Related Goal", "Read when checking strategic alignment"))
        if components.has("workitem"):
            sources.append(ContextSource("workitems", "workitems",
                                         "workitem://%s/index" % slug, "Active WorkItems",
                                         "Read when checking execution"))
        sources.extend(_explicit_sources(config))
        return ContextInventory(tuple(sources), self.default_sinks, self.default_channels)

    def instructions(self, subject, environment):
        return ContextInstructions((
            "Treat the Project row as the structured authority.",
            "Keep Git documents as referenced bodies and load only relevant material.",
            "Apply owner, membership, and exposure checks before following references.",
        ))

    def compile(self, subject, environment):
        return compile_context(self, subject, environment)


def _explicit_sources(config):
    rows = []
    for index, ref in enumerate(config.environment.explicit_refs):
        rows.append(ContextSource("explicit-%d" % index, "explicit", ref,
                                  "Explicit instance reference", "Read only when relevant"))
    for item in config.sources:
        if item.get("disabled") or not item.get("ref"):
            continue
        rows.append(ContextSource(item["id"], item["kind"], item["ref"],
                                  "Explicit instance source", "Read only when relevant",
                                  required=bool(item.get("required")),
                                  audience=tuple(item.get("audience") or ("assistant",)),
                                  budget=item.get("budget")))
    return rows
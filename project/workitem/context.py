"""Compile WorkItem context from structured facts and stable resource references."""

from domain import (ContextChannel, ContextConfig, ContextGuide, ContextInstructions,
                    ContextInventory, ContextSink, ContextSource, compile_context)
from project.workitem.model import WorkItem, work_unit_ref


class WorkItemContext:
    target = WorkItem
    resource_template = "workitem://{project}/{workitem}/context"
    default_sources = (
        ContextSource("workitem", "workitem", "workitem://{project}/{workitem}",
                      "WorkItem facts", "Read before acting", required=True),
        ContextSource("work-unit", "work-unit", "work://{project}/{unit}",
                      "Work Unit documents", "Read the relevant work document", required=True),
        ContextSource("project", "project", "project://{project}",
                      "Owning Project", "Read when project constraints matter"),
        ContextSource("goals", "goals", "goal://index",
                      "Related Goals", "Read when strategic alignment matters"),
        ContextSource("cards", "cards", "board://{project}/mine",
                      "Card projection", "Read when coordinating execution"),
    )
    default_sinks = (
        ContextSink("workitem-update", "workitem", "workitem_update",
                    "Update mutable WorkItem facts", "Write within host CAS"),
        ContextSink("ledger", "ledger", "workitem_ledger",
                    "Append concern verdicts", "Write after execution evidence exists"),
    )
    default_channels = (
        ContextChannel("execution", "backlog", "Coordinate through the bound Card DAG",
                       read_via="board://{project}/mine", write_via="workitem_ledger"),
    )

    def guide(self):
        return ContextGuide(
            "WorkItem context",
            "Keep the WorkItem and its active Card scope prominent; follow Project and Goal references only when needed.",
        )

    def inventory(self, subject, environment):
        config = ContextConfig.from_mapping(subject.context, host_kind="workitem")
        unit_ref = work_unit_ref(subject.context)
        project = str(subject.project_ref).removeprefix("project://")
        sources = [
            ContextSource("workitem", "workitem", WorkItem.ref_of(subject.key), "WorkItem facts",
                          "Read before acting", required=True),
            ContextSource("work-unit", "work-unit", unit_ref, "Work Unit documents",
                          "Read the relevant work document", required=True),
            ContextSource("project", "project", subject.project_ref, "Owning Project",
                          "Read when project constraints matter"),
        ]
        for goal_ref in subject.goal_refs or []:
            goal = str(goal_ref).removeprefix("goal://")
            sources.append(ContextSource("goal-%s" % goal, "goal", goal_ref,
                                         "Related Goal", "Read when alignment matters"))
        sources.append(ContextSource("cards", "cards", "board://%s/mine" % project,
                                     "Card projection", "Read when coordinating execution"))
        sources.extend(_explicit_sources(config))
        return ContextInventory(tuple(sources), self.default_sinks, self.default_channels)

    def instructions(self, subject, environment):
        return ContextInstructions((
            "Treat the WorkItem row as the business-work authority.",
            "Treat the active Card scope as the immediate execution boundary.",
            "Load Project, Goal, and document bodies only when the task requires them.",
            "Do not broaden tool policy, visibility, or mutation rights from context configuration.",
        ))

    def compile(self, subject, environment):
        return compile_context(self, subject, environment)


def _explicit_sources(config):
    rows = []
    for index, ref in enumerate(config.environment.explicit_refs):
        rows.append(ContextSource("explicit-%d" % index, "explicit", ref,
                                  "Explicit instance reference", "Read only when relevant"))
    for item in config.sources:
        if item.get("id") == "work-unit" or item.get("disabled") or not item.get("ref"):
            continue
        rows.append(ContextSource(item["id"], item["kind"], item["ref"],
                                  "Explicit instance source", "Read only when relevant",
                                  required=bool(item.get("required")),
                                  audience=tuple(item.get("audience") or ("assistant",)),
                                  budget=item.get("budget")))
    return rows

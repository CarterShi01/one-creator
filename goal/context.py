"""Compile Goal context from typed host facts and stable resource references.

Static guidance stays here; persisted configuration carries instance differences.
"""

from domain import (ContextChannel, ContextConfig, ContextGuide, ContextInstructions,
                    ContextInventory, ContextSink, ContextSource, compile_context)
from goal.model import Goal


class GoalContext:
    target = Goal
    resource_template = "goal://{goal}/context"
    default_sources = (
        ContextSource("goal", "goal", "goal://{goal}", "Goal facts",
                      "Read before changing priorities", required=True),
        ContextSource("area", "area", "area://{area}", "Owning Area facts",
                      "Read when balancing attention"),
        ContextSource("projects", "projects", "project://index", "Related Projects",
                      "Read when choosing execution scope"),
        ContextSource("workitems", "workitems", "workitem://index", "Active WorkItems",
                      "Read when checking current execution"),
        ContextSource("memory", "memory", "memory://project/index", "Selected memory",
                      "Read only when durable prior learning is needed"),
    )
    default_sinks = (
        ContextSink("goal-update", "goal", "goal_upsert", "Update Goal facts",
                    "Write only after explicit approval", approval="explicit-human-confirmation"),
    )
    default_channels = ()

    def guide(self):
        return ContextGuide("Goal context", "Keep the outcome and success criteria prominent; follow references on demand.")

    def inventory(self, subject, environment):
        config = ContextConfig.from_mapping(subject.context, host_kind="goal")
        area = getattr(subject.area, "key", subject.area)
        sources = [
            ContextSource("goal", "goal", Goal.ref_of(subject.key), "Goal facts",
                          "Read before changing priorities", required=True),
            ContextSource("area", "area", "area://%s" % area, "Owning Area facts",
                          "Read when balancing attention"),
            ContextSource("projects", "projects", "project://index", "Related Projects",
                          "Read when choosing execution scope"),
            ContextSource("workitems", "workitems", "workitem://index?goal=%s" % subject.key,
                          "Active WorkItems", "Read when checking current execution"),
        ]
        if "project" in config.environment.memory_scopes:
            sources.append(ContextSource("memory", "memory", "memory://project/index",
                                         "Selected memory",
                                         "Read only when durable prior learning is needed"))
        sources.extend(_explicit_sources(config))
        return ContextInventory(tuple(sources), self.default_sinks, self.default_channels)

    def instructions(self, subject, environment):
        return ContextInstructions((
            "Treat the Goal row as the structured authority.",
            "Load referenced bodies only when the task requires them.",
            "Do not broaden visibility or mutation rights from context configuration.",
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
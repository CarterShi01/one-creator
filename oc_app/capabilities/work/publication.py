"""Task result and Root affair publication responsibilities."""

from contexture import PostProcess

from oc_app.capabilities.project.publication import ProjectKnowledgePublication


class TaskPublication(PostProcess):
    def __init__(self) -> None:
        super().__init__(
            name="task-result",
            description="Publish reviewable Task findings and acceptance evidence.",
            instructions=(
                "Publish the selected Task's result into its existing Task Context with "
                "work/task-context write-result and append-result; "
                "do not create another mailbox, lifecycle, or parallel record. Read brief.md and "
                "the current result documents with work/task-context read-context "
                "when needed. Write concise, durable findings: "
                "outcomes, decisions, changed refs, evidence links, blockers, and unexpected "
                "discoveries that a person or direct dependent Task can use. Record evidence "
                "against every brief acceptance criterion in acceptance.md. End it with exactly "
                "one standalone conclusion: `OC-ACCEPTANCE: PASS` only after every criterion "
                "passed, `OC-ACCEPTANCE: PARTIAL` when bounded evidence remains incomplete, or "
                "`OC-ACCEPTANCE: BLOCKED` when a genuine deliverable blocker remains. During "
                "automatic execution, judge those criteria from the requested "
                "deliverable and observable evidence, not from the Task's lifecycle status: "
                "Work moves an automatic Task to done when its holder submits. Do not call "
                "move-task, and do not withhold the PASS line merely because the Task is not "
                "done yet or a direct lifecycle mutation is refused. Submit with the matching "
                "succeeded, partial or blocked outcome; never label partial or blocked evidence "
                "PASS. Report the actual publication state before finishing."
            ),
        )


class RootTaskPublication(PostProcess):
    def __init__(self) -> None:
        super().__init__(
            name="root-task-result",
            description="Consolidate one complete affair and consider long-term Project knowledge.",
            instructions=(
                "Close the complete affair in order. First open the task-result child and "
                "publish the Root Task's aggregate findings and acceptance evidence. The Root "
                "summary must cover the whole Task DAG, so inspect constituent Task refs and "
                "their findings when needed instead of assuming inherited.md contains the "
                "transitive closure. Preserve source refs in the Root findings. Only after the "
                "Root Task result is durable should you enter this Publication's declared "
                "Project knowledge publication and decide which conclusions, if any, deserve "
                "long-term curation; a Task may optionally belong to a Project, and a Root "
                "Task without one has no Project knowledge to curate."
            ),
            children=[TaskPublication()],
            post_process=ProjectKnowledgePublication(),
        )


__all__ = ["RootTaskPublication", "TaskPublication"]

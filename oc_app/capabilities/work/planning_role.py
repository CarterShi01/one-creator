"""Progressively disclosed planning skills over the authoritative Task DAG."""

from __future__ import annotations

from contexture import Role, Skill, Tool


class PlanningContext(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="context",
            description="Read existing Project work and applicable Team Profiles before planning.",
            read_only=True,
        )

    async def invoke(self, project: str, task_limit: int = 200) -> dict:
        return self.channels.work_api.planning_context(project, task_limit=task_limit)


class ValidatePlan(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="validate-plan",
            description="Normalize and preview a proposed Task DAG and Profile assignments without writing state.",
            read_only=True,
        )

    async def invoke(
        self, project: str, root_key: str, tasks: list[dict],
        advisors: list[str] | None = None,
        spec: dict | None = None,
    ) -> dict:
        return self.channels.work_api.validate_plan(
            project, tasks, root_key=root_key, advisors=advisors, spec=spec,
        )


class CommitPlan(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="commit-plan",
            description="Commit the exact validated preview as idempotent Tasks, Root spec, Context briefs, and DAG edges.",
        )

    async def invoke(
        self, project: str, root_key: str, tasks: list[dict], plan_digest: str,
        advisors: list[str] | None = None,
        spec: dict | None = None,
    ) -> dict:
        return self.channels.work_api.commit_plan(
            project, tasks, root_key=root_key, plan_digest=plan_digest,
            advisors=advisors, spec=spec,
        )


class FrameOutcome(Skill):
    def __init__(self) -> None:
        super().__init__(
            name="frame-outcome",
            description="Turn an intent into observable outcomes and choose an appropriate planning depth.",
            instructions=(
                "Frame the requested outcome before naming people or tools. Separate constraints, "
                "unknowns, deliverables, and observable acceptance. Choose L0 for work completed in "
                "this session, L1 for one durable Task, L2 for a normal dependency DAG, and L3 only "
                "when specialist perspectives materially change the decomposition. Do not create "
                "ceremonial cards for activities that do not yield a reviewable outcome."
            ),
        )


class ComposeTeam(Skill):
    def __init__(self) -> None:
        super().__init__(
            name="compose-team",
            description="Match required capabilities to applicable Team Profiles without creating a Squad.",
            instructions=(
                "First describe each workstream in capability-neutral language. Then match required "
                "capabilities against the Profiles returned by planning context. An advisor is a "
                "temporary planning lens in the current session; it is not durable Team state. An "
                "execution assignment is the assignee on a Task. Prefer the smallest complementary "
                "set, avoid duplicate perspectives, expose capability gaps, and never invent a "
                "Profile. An unassigned automatic Task uses the Project's default execution slot; "
                "assign a Profile only when its declared capability or Hand must be fixed. "
                "For L3, open each selected advisor's role_ref and apply its declared remit as a "
                "distinct critique lens before finalizing the draft. This is consultation, not a "
                "spawned execution session. Never select a machine, Runner, Agent, Lane, or exact "
                "host during planning."
            ),
            uses=("work/planning/context",),
        )


class DesignTaskDag(Skill):
    def __init__(self) -> None:
        super().__init__(
            name="design-task-dag",
            description="Split work by outcomes and information handoffs, then add only real dependency edges.",
            instructions=(
                "Give every Task a stable short key, action-oriented title, one outcome, explicit "
                "acceptance, required capabilities, execution mode, and depends_on keys. Split at "
                "reviewable artifacts, different capability ownership, independent retry boundaries, "
                "or genuine parallel work. Keep work together when the handoff would add no value. "
                "An edge means the child cannot start without a concrete output from the parent; do "
                "not encode mere chronology. Add one final Root Task for integration and overall "
                "acceptance; every other Task must reach that Root through dependency edges. The "
                "Root is the final sink, never the first planning Task. A one-Task affair uses that "
                "Task as its own Root. Keep the DAG shallow and maximize safe parallelism."
            ),
        )


class CritiquePlan(Skill):
    def __init__(self) -> None:
        super().__init__(
            name="critique-plan",
            description="Challenge a draft for missing outcomes, fake dependencies, capability gaps, and excess fragmentation.",
            instructions=(
                "Before validation, check that the plan covers the user's whole outcome, every Task "
                "has observable acceptance, every edge carries an actual prerequisite, the unique "
                "Root performs final integration and overall acceptance, assigned Profiles apply to "
                "the Project, and the number of Tasks is the minimum that preserves "
                "ownership, parallelism, review, and retry boundaries. Merge fragments that only pass "
                "conversation between the same owner; report unresolved capability gaps rather than "
                "fabricating roles."
            ),
        )


class PlanWork(Skill):
    def __init__(self) -> None:
        super().__init__(
            name="plan-work",
            description="Orchestrate outcome framing, optional advisor composition, Task decomposition, critique, preview, and commit.",
            instructions=(
                "Run this sequence: (1) read planning context; (2) frame the outcome and choose L1, "
                "L2, or L3; (3) for L3 select only the Team Profiles whose perspectives are needed "
                "while drafting and open their role_ref cards; (4) design capability-neutral "
                "workstreams; (5) match execution "
                "Profiles and refine the DAG; (6) critique it once; (7) call validate-plan. Show the "
                "normalized whole-affair spec, Tasks, Root Task, dependency edges, advisor lenses, execution assignments, Hand "
                "coverage, and gaps in one preview. Do not call commit-plan until the user explicitly "
                "confirms that preview. Then submit the exact same root_key, spec, tasks, advisors, and plan_digest. "
                "If a provider or Context write fails mid-commit, retry the same digest; completed "
                "cards deduplicate and existing managed Context documents are preserved. "
                "There is no durable Plan or Squad: only commit-plan creates state, and that state is "
                "the Project's authoritative Tasks, Root spec, Context briefs, and dependency edges."
            ),
            uses=(
                "work/planning/frame-outcome",
                "work/planning/compose-team",
                "work/planning/design-task-dag",
                "work/planning/critique-plan",
                "work/planning/context",
                "work/planning/validate-plan",
                "work/planning/commit-plan",
            ),
        )


class PlanningRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="planning",
            description="Preview and idempotently commit a small Task DAG without introducing Plan or Squad state.",
            instructions=(
                "Planning is a pure preview until commit-plan. Team Profiles supply planning lenses "
                "and execution assignments; Kanboard remains the only Task and DAG authority. Open "
                "plan-work for the complete orchestration procedure."
            ),
            skills=[
                PlanWork(), FrameOutcome(), ComposeTeam(), DesignTaskDag(), CritiquePlan(),
            ],
            tools=[PlanningContext(), ValidatePlan(), CommitPlan()],
        )


__all__ = ["PlanningRole"]

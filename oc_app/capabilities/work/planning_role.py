"""Progressively disclosed planning skills over the authoritative Task DAG."""

from __future__ import annotations

from contexture import Role, Skill, Tool

from oc_app.capabilities.access import services


class PlanningContext(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="context",
            description="Read existing work and applicable Team Profiles before planning; a plan may optionally belong to a Project.",
            read_only=True,
        )

    async def invoke(
        self, project: str | None = None, task_id: str | None = None, task_limit: int = 200,
        context_byte_budget: int = 262_144,
    ) -> dict:
        return services(self).work_api.planning_context(
            project=project, task_id=task_id, task_limit=task_limit,
            context_byte_budget=context_byte_budget,
        )


class ValidatePlan(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="validate-plan",
            description="Normalize and preview a proposed Task DAG and Profile assignments without writing state.",
            read_only=True,
        )

    async def invoke(
        self, root_key: str, tasks: list[dict], project: str | None = None,
        advisors: list[str] | None = None,
        spec: dict | None = None,
        inspection: dict | None = None,
    ) -> dict:
        return services(self).work_api.validate_plan(
            tasks, root_key=root_key, project=project, advisors=advisors, spec=spec,
            inspection=inspection,
        )


class CommitPlan(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="commit-plan",
            description="Commit the exact validated preview as idempotent Tasks, Root spec, Context briefs, and DAG edges.",
        )

    async def invoke(
        self, root_key: str, tasks: list[dict], plan_digest: str,
        project: str | None = None,
        advisors: list[str] | None = None,
        spec: dict | None = None,
        inspection: dict | None = None,
    ) -> dict:
        return services(self).work_api.commit_plan(
            tasks, root_key=root_key, plan_digest=plan_digest, project=project,
            advisors=advisors, spec=spec, inspection=inspection,
        )


class GetPlanReceipt(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="plan-receipt",
            description="Read the immutable accepted Plan evidence for one digest.",
            read_only=True,
        )

    async def invoke(self, plan_digest: str, project: str | None = None) -> dict:
        return services(self).work_api.plan_receipt(plan_digest, project=project)


class TaskChangeEvidence(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="task-change-evidence",
            description="List append-only allocation, dependency, and archive changes for one Task.",
            read_only=True,
        )

    async def invoke(self, task_id: str, project: str | None = None, limit: int = 200) -> dict:
        return services(self).work_api.task_change_evidence(
            task_id, project=project, limit=limit,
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
                "First describe each workstream in capability-neutral language. Phase 1: use only "
                "the Profile name, description, and role_ref returned by planning context to shortlist "
                "candidate Roles. Phase 2: call contexture_inspect once with the candidate refs; if "
                "needed, inspect selected refs returned in their direct member routing cards. Never "
                "open or invoke a candidate Profile while planning. Then choose an explicit allocation: "
                "assigned with zero or more lead/contributor/reviewer entries as allowed, unresolved "
                "with concrete gaps, or no_team_required with a reason. Prefer the smallest complementary "
                "set, retain alternatives only as evidence, and never invent a Profile, machine, Runner, "
                "Agent, Lane, Host, Harness, or Session. Advisors are planning lenses, not spawned work."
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
                "or genuine parallel work. Every Task must carry an explicit allocation object with "
                "state, assignments, alternatives, rationale, and capability_gaps. Keep work together "
                "when the handoff would add no value. An edge means the child cannot start without a concrete output from the parent; do "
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
                "the plan's Project (or to every Project when the plan has none), automatic assigned Tasks have exactly one lead, unresolved automatic "
                "Tasks remain non-dispatchable, and the number of Tasks is the minimum that preserves "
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
                "Run this sequence: (1) read planning context, including the target Task closure when "
                "one is supplied; (2) frame the outcome and choose L1, L2, or L3; (3) design "
                "capability-neutral workstreams; (4) shortlist candidate Team Roles from description-only "
                "cards; (5) inspect those candidates with contexture_inspect, following member refs only "
                "when necessary and never opening or invoking a candidate; (6) match execution "
                "Profiles and refine the DAG; (7) critique it once; (8) call validate-plan. Show the "
                "normalized whole-affair spec, Tasks, Root Task, dependency edges, candidate evidence, advisor lenses, allocations, Hand "
                "coverage, and gaps in one preview. Do not call commit-plan until the user explicitly "
                "confirms that preview. Then submit the exact same root_key, spec, tasks, inspection, advisors, and plan_digest. "
                "If a provider or Context write fails mid-commit, retry the same digest; completed "
                "cards deduplicate and existing managed Context documents are preserved. "
                "OC Work remains the authoritative Task DAG. A successful commit also appends an "
                "immutable PlanCommitReceipt as evidence; it is not another executable Plan or Squad."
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
            description="Inspect Team candidates, preview, and idempotently commit an allocated Task DAG.",
            instructions=(
                "Planning is a pure preview until commit-plan. A plan's Tasks may optionally "
                "belong to one Project. Team Profiles supply planning lenses "
                "and execution assignments; OC Work remains the only Task and DAG authority. Open "
                "plan-work for the complete orchestration procedure."
            ),
            skills=[
                PlanWork(), FrameOutcome(), ComposeTeam(), DesignTaskDag(), CritiquePlan(),
            ],
            tools=[
                PlanningContext(), ValidatePlan(), CommitPlan(),
                GetPlanReceipt(), TaskChangeEvidence(),
            ],
        )


__all__ = ["PlanningRole"]

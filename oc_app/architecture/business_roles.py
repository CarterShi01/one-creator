"""Independent read-model projections of OC App's real business domains.

These Roles deliberately do not import or subclass the Runtime capability
declarations.  Each card names one stable Runtime ref as evidence that the
projected domain still exists, while the Architecture compiler keeps the whole
tree unbound and non-executable.
"""

from __future__ import annotations

from dataclasses import dataclass

from contexture import Role


@dataclass(frozen=True, slots=True)
class BusinessDomainSpec:
    name: str
    owner: str
    description: str
    boundary: str
    runtime_ref: str


BUSINESS_DOMAINS = (
    BusinessDomainSpec(
        "goal",
        "Goal",
        "Own enduring Areas, finite Goals, current Focus, and goal-scoped context.",
        "Human judgement retains attention budget and status; projects consume direction rather than owning it.",
        "goal/list-goals",
    ),
    BusinessDomainSpec(
        "project",
        "Project",
        "Own Project identity, lifecycle, membership, capability scope, and project context.",
        "A Project binds work to direction; it does not own Goal truth or execution-provider state.",
        "project/list-projects",
    ),
    BusinessDomainSpec(
        "project-intent",
        "Project Intent",
        "Own the typed normative intent graph inside a Project.",
        "Intent records accepted or proposed product truth; graph errors remain evidence and are never silently repaired.",
        "project-intent/read-intent-graph",
    ),
    BusinessDomainSpec(
        "project-adoption",
        "Project Adoption",
        "Reconcile historical local Agent evidence into a reviewable OC adoption plan.",
        "Historical sessions are untrusted evidence; object changes require an exact reviewed plan and binding receipt.",
        "project-adoption/get-adoption-run",
    ),
    BusinessDomainSpec(
        "work",
        "Kanboard Work",
        "Own Project Tasks, their lifecycle, and the single business dependency DAG.",
        "Kanboard is authoritative; Ready is derived and OC stores no shadow Task, claim, lease, or execution state.",
        "work/task-graph",
    ),
    BusinessDomainSpec(
        "automation",
        "Prefect Automation",
        "Own scheduling, retry, concurrency, and durable pause for one automatic Task turn.",
        "Prefect owns Flow Runs but not the business DAG; OC persists only Task/Flow/Session reference joins.",
        "work/task-attempts",
    ),
    BusinessDomainSpec(
        "hands",
        "Hands",
        "Own the OC-facing facade for Omnigent Agent, Host, Harness, and Session lifecycle.",
        "Omnigent retains live execution state; Task-to-Session bindings contain references only.",
        "hands/capabilities",
    ),
    BusinessDomainSpec(
        "legacy-work-compatibility",
        "Legacy Work Compatibility",
        "Expose migration-era WorkItem, WorkPlan, Execution, and Runner data read/write compatibility.",
        "No new Project Task path may import this branch; removal waits for observed zero calls and data disposition.",
        "workitem/list-workitems",
    ),
    BusinessDomainSpec(
        "infrastructure",
        "Infrastructure",
        "Own machine identity and assurance exposed to OC business policy.",
        "Machine declarations are stable authority; live Host and Session readiness belongs to the responsible provider.",
        "infrastructure/machines/get",
    ),
    BusinessDomainSpec(
        "team",
        "Team",
        "Own Profiles, Skills, roster composition, Squads, and declaration decisions.",
        "Team describes who and what capability should participate; it does not own execution Sessions or work acceptance.",
        "team/ops/list-hands",
    ),
    BusinessDomainSpec(
        "notebook",
        "Notebook",
        "Own the OC-facing contract for external Markdown and Git knowledge.",
        "Notebook paths are stable refs while content authority remains in the external knowledge provider.",
        "notebook/search",
    ),
    BusinessDomainSpec(
        "activity",
        "Activity",
        "Own replaceable observations of seat presence and machine Session inventory.",
        "Activity is telemetry rather than business completion, identity, or provider health authority.",
        "activity/activity-query",
    ),
    BusinessDomainSpec(
        "desk",
        "Desk",
        "Own the authenticated principal's Central Desk file surface through Storage.",
        "Desk provides scoped file operations and CAS; it does not redefine the business objects stored elsewhere.",
        "desk/list",
    ),
    BusinessDomainSpec(
        "memory",
        "Memory",
        "Own durable project and global memory plus work-context documents.",
        "Memory stores durable context under host-derived ownership; transient Agent context is not automatically durable truth.",
        "memory/read",
    ),
    BusinessDomainSpec(
        "account",
        "Account",
        "Own platform accounts, session epoch, and admission credentials.",
        "Authentication establishes request identity; Project membership still owns business-object visibility.",
        "account/get-my-account",
    ),
    BusinessDomainSpec(
        "schedule",
        "Schedule",
        "Own scheduled-work semantics, authorization, and provider-job ownership.",
        "Schedule owns OC intent and access while Resident Hermes owns physical jobs, clock, and delivery.",
        "schedule/list-schedule",
    ),
    BusinessDomainSpec(
        "conversation",
        "Conversation",
        "Own cross-endpoint human and Agent conversation indexes.",
        "Conversation stores human inputs and provider run pointers; answer bodies remain provider-owned.",
        "conversation/list-conversations",
    ),
    BusinessDomainSpec(
        "audit",
        "Audit",
        "Own metadata-only, owner-scoped change receipts.",
        "Receipts point to targets and evidence without duplicating business content or replacing domain ledgers.",
        "audit/append",
    ),
)


class BusinessDomain(Role):
    """One structural projection of an independently executable Runtime domain."""

    def __init__(self, spec: BusinessDomainSpec) -> None:
        super().__init__(
            name=spec.name,
            description=spec.description,
            instructions=(
                f"Runtime owner: {spec.owner}. {spec.boundary} "
                f"Representative Runtime capability: `{spec.runtime_ref}`. "
                "This Architecture node is context only: it has no Binding and "
                "cannot invoke the Runtime capability. Execution requires a "
                "separate authorized Runtime MCP session."
            ),
        )


class OneCreatorBusiness(Role):
    """The business-domain half of the independent OC architecture read model."""

    def __init__(self) -> None:
        super().__init__(
            name="one-creator-business",
            description="Read OC App through its real business-domain ownership boundaries.",
            instructions=(
                "Choose the domain that owns the business fact or lifecycle in question. "
                "Each child projects one real Runtime domain and names a representative "
                "Runtime ref, but this whole branch is an independently authored, unbound "
                "read model. It cannot execute business capabilities and must not be used "
                "as evidence of live object or provider state."
            ),
            children=[BusinessDomain(spec) for spec in BUSINESS_DOMAINS],
        )


__all__ = ["BUSINESS_DOMAINS", "BusinessDomainSpec", "OneCreatorBusiness"]

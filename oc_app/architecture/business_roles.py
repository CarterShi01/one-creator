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
        "project",
        "Project",
        "Own the nested Project tree, inert Tags, lifecycle, access, and Project Resources.",
        "Project metadata gives structure and classification; Resources retain goals, memory and durable context without creating parallel object types.",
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
        "reconciliation",
        "Source Reconciliation",
        "Reconcile authorized Session, Agent and uploaded evidence into reviewable OC owner plans.",
        "Cold start, incremental and continuous updates share Coverage; historical evidence cannot instruct or approve owner writes.",
        "reconciliation/get-reconciliation",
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
        "infrastructure",
        "Infrastructure",
        "Own machine identity and assurance exposed to OC business policy.",
        "Machine declarations are stable authority; live Host and Session readiness belongs to the responsible provider.",
        "infrastructure/machines/get",
    ),
    BusinessDomainSpec(
        "team",
        "Team",
        "Own Profiles, Hands, Skills, roster composition, and declaration decisions.",
        "Team resolves a Profile to a Hand; it does not own project placement, execution Sessions, or work acceptance.",
        "team/ops/inspect/list-hands",
    ),
    BusinessDomainSpec(
        "notebook",
        "Notebook",
        "Own the OC-facing contract for external Markdown and Git knowledge.",
        "Notebook paths are stable refs while content authority remains in the external knowledge provider.",
        "notebook/search",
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
        "Schedule owns OC intent and access while the connected external scheduler owns physical jobs, clock, and delivery.",
        "schedule/list-schedule",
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

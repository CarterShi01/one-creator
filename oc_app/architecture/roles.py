"""The manually authored architecture tree accepted by ADR 0124."""

from __future__ import annotations

from contexture import Role, Skill, Tool


class StructuralFact(Tool):
    """A relation disclosed structurally by the unbound architecture Index."""

    def __init__(self, *, name: str, description: str) -> None:
        super().__init__(name=name, description=description, read_only=True)

    async def invoke(self) -> None:  # pragma: no cover - no binding can reach it
        raise RuntimeError("Architecture structural facts are not executable.")


class Brain(Skill):
    def __init__(self) -> None:
        super().__init__(
            name="brain",
            description=(
                "Analyze a proposed system change from sourced architecture facts."
            ),
            instructions=(
                "Act as a read-only architecture decision partner. First open the "
                "responsibility that owns the proposed change; open deeper provider "
                "facts only when the decision depends on implementation or deployment. "
                "Treat opened cards and their source refs as facts; label every conclusion "
                "that is not stated by a card as an inference. Compare at least the status "
                "quo with the proposed change, and do not manufacture symmetry between "
                "product owners, providers, deployed units, or physical runtime locations. "
                "Return these sections: facts (with refs), inferences, options, "
                "trade-offs, risks, verification, and decision-needed. Never claim "
                "live health from this static view. Never invoke, persist an ADR, "
                "commit, deploy, or silently hand work to a runtime surface. Mark "
                "missing evidence explicitly and ask the user to choose before any "
                "separate execution session acts."
            ),
            uses=(
                "one-creator-system/product-direction",
                "one-creator-system/hand-management",
                "one-creator-system/work-lifecycle",
                "one-creator-system/knowledge-context",
                "one-creator-system/deployment-boundaries",
            ),
        )


class ResidentAutomation(Role):
    def __init__(self) -> None:
        super().__init__(
            name="resident-automation",
            description="Own scheduled and event-driven resident Agent policy.",
            instructions=(
                "Schedule and Agent Run own OC authorization and business intent. "
                "Open the provider fact only to inspect physical Home, cron, IM, or "
                "resident-session custody."
            ),
            tools=[StructuralFact(
                name="provider-hermes",
                description=(
                    "Resident Hermes owns Provider Home, cron, IM/webhook, native "
                    "memory, sessions, and the long-running event loop."
                ),
            )],
        )


class HandManagement(Role):
    def __init__(self) -> None:
        super().__init__(
            name="hand-management",
            description="Own accounts, credentials, Hand profiles, squads, and placement.",
            instructions=(
                "Account and Team inside OC App own Hand identity, profiles, resources, "
                "credentials, placement and approval. A Hand is not a top-level source "
                "directory. Resident automation is a child responsibility because it "
                "adds lifecycle policy beyond an interchangeable interactive Hand."
            ),
            children=[ResidentAutomation()],
        )


class WorkExecution(Role):
    def __init__(self) -> None:
        super().__init__(
            name="work-execution",
            description="Own planning, claim/lease, HITL, and business completion control.",
            instructions=(
                "WorkPlan owns planning semantics and Execution owns claim/lease, HITL "
                "and completion write-back. Provider facts below remain separate: a "
                "Card graph is not a WorkItem, and a durable flow is not evidence that "
                "the business change was accepted."
            ),
            tools=[
                StructuralFact(
                    name="authority-kanboard",
                    description="Kanboard is the external authority for Card/DAG state.",
                ),
                StructuralFact(
                    name="provider-prefect",
                    description=(
                        "Prefect owns durable flow attempts, retries, waits, and checkpoints."
                    ),
                ),
            ],
        )


class RuntimeSession(Role):
    def __init__(self) -> None:
        super().__init__(
            name="runtime-session",
            description="Own OC managed-Session intent, binding, and control receipts.",
            instructions=(
                "The OC Runtime Session module owns only managed intent, business refs, "
                "Host links and content-free orchestration. Open the provider fact for "
                "physical Session, workspace, terminal, transcript, files or live state."
            ),
            tools=[StructuralFact(
                name="provider-omnigent",
                description=(
                    "Omnigent owns physical Host/Harness/Session readiness and the live "
                    "workspace, terminal, transcript, files, usage, and control plane."
                ),
            )],
        )


class WorkLifecycle(Role):
    def __init__(self) -> None:
        super().__init__(
            name="work-lifecycle",
            description="Separate business work control from physical Agent sessions.",
            instructions=(
                "Enter work-execution for planning and durable business control. Enter "
                "runtime-session for managed Agent execution intent. They collaborate by "
                "stable refs and receipts; they are not one broad runtime module."
            ),
            children=[WorkExecution(), RuntimeSession()],
        )


class ProductDirection(Role):
    def __init__(self) -> None:
        super().__init__(
            name="product-direction",
            description="Own why work exists, where it belongs, and how acceptance is judged.",
            instructions=(
                "Goal owns direction and attention; Project owns durable work lines; "
                "WorkItem owns one change's objective, constraints, acceptance and ledger. "
                "Do not infer any of these owners from repository directories."
            ),
        )


class KnowledgeContext(Role):
    def __init__(self) -> None:
        super().__init__(
            name="knowledge-context",
            description="Own durable context policy while preserving external knowledge authority.",
            instructions=(
                "Memory owns OC long-term append policy and Notebook owns the OC-facing "
                "knowledge contract. Open the provider fact only when the physical "
                "knowledge store affects a decision."
            ),
            tools=[StructuralFact(
                name="provider-silverbullet",
                description=(
                    "SilverBullet is a Notebook implementation/authority for knowledge "
                    "content, not a product responsibility owner."
                ),
            )],
        )


class DeploymentBoundaries(Role):
    def __init__(self) -> None:
        super().__init__(
            name="deployment-boundaries",
            description="Explain declared deployed units without turning them into product owners.",
            instructions=(
                "Operations maintains an internal deployment projection sourced from explicit "
                "declarations. A service, process, image, top-level folder, or owner_ref hint "
                "does not create a Contexture Role. Live health belongs to provider diagnostics."
            ),
        )


class OneCreatorSystem(Role):
    def __init__(self) -> None:
        super().__init__(
            name="one-creator-system",
            description="Read One Creator by stable product responsibilities and authority seams.",
            instructions=(
                "Choose the responsibility that owns the decision. Provider and deployed-unit "
                "facts are deliberately deeper and should be opened only for implementation "
                "diagnosis. This is a static, sourced architecture view, never live operations."
            ),
            children=[
                ProductDirection(),
                HandManagement(),
                WorkLifecycle(),
                KnowledgeContext(),
                DeploymentBoundaries(),
            ],
            skills=[Brain()],
        )


__all__ = ["OneCreatorSystem"]

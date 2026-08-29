"""The manually authored architecture tree accepted by ADRs 0124 and 0125."""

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
                "one-creator-system/resident-automation",
                "one-creator-system/knowledge-context",
                "one-creator-system/deployment-boundaries",
            ),
        )


class ResidentAutomation(Role):
    def __init__(self) -> None:
        super().__init__(
            name="resident-automation",
            description="Separate resident Agent policy from its long-running provider runtime.",
            instructions=(
                "OC App Schedule and Agent Run own authorization, business intent and "
                "human-facing control. Resident Hermes independently owns its identity, "
                "Home, continuous timeline, cron, IM/webhook and long-running event loop. "
                "Open the provider fact only when that physical custody affects a decision."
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
            description="Expose the Hand product abstraction while separating execution custody.",
            instructions=(
                "OC App Account, Team and the Hands facade own human/Agent-facing identity, "
                "profiles, authorization, business refs and approval. The Hands Plane owns "
                "Host, Harness and Session inventory, placement, binding, live control and "
                "reconciliation. Open hands-control when concrete execution custody matters."
            ),
            children=[HandsControl()],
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


class HandsControl(Role):
    def __init__(self) -> None:
        super().__init__(
            name="hands-control",
            description="Own managed Host, Harness and Session lifecycle behind the OC facade.",
            instructions=(
                "Hands owns execution-resource inventory, placement, Session binding, Host "
                "links, control receipts and provider reconciliation. OC App supplies the "
                "business grant and stable facade; WorkExecution retains ordering and "
                "acceptance. Open the provider fact for Omnigent-specific live state."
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
            description="Own business work planning, execution ordering and acceptance.",
            instructions=(
                "Enter work-execution for planning and durable business control. It grants "
                "work to Hands through stable refs and consumes receipts, but does not own "
                "physical Host, Harness, Session or provider state."
            ),
            children=[WorkExecution()],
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
                ResidentAutomation(),
                KnowledgeContext(),
                DeploymentBoundaries(),
            ],
            skills=[Brain()],
        )


__all__ = ["OneCreatorSystem"]

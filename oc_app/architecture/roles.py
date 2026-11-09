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
                "one-creator-system/work-lifecycle/task-authority",
                "one-creator-system/work-lifecycle/task-automation",
                "one-creator-system/resident-capabilities",
                "one-creator-system/knowledge-context",
                "one-creator-system/deployment-boundaries",
                "one-creator-business",
            ),
        )


class ResidentCapabilities(Role):
    def __init__(self) -> None:
        super().__init__(
            name="resident-capabilities",
            description="Describe the provider-neutral boundary for persistent Agent capabilities.",
            instructions=(
                "OC exposes one stable Resident domain for persistent Provider declarations, "
                "unattended Automation Definitions and Runs, and external Connections. Providers "
                "remain replaceable runtime components: API-managed adapters may execute control "
                "commands, while Agent-reported adapters only record bounded observations through "
                "OC MCP. Provider instances are dynamic data below the Runtime resident Role, never "
                "vendor-specific Architecture Roles. Machine, Hands, Information Event and Team "
                "agentgateway authority remain separate."
            ),
            tools=[
                StructuralFact(
                name="provider-contract",
                description=(
                    "Resident Providers use either api-managed control or an agent-reported "
                    "evidence ledger without changing the stable capability tree."
                ),
                ),
                StructuralFact(
                    name="eventual-observation",
                    description=(
                        "Capability and Connection observations are freshness-qualified, eventually "
                        "consistent evidence; user commands and Run transitions still converge promptly."
                    ),
                ),
            ],
        )


class HandManagement(Role):
    def __init__(self) -> None:
        super().__init__(
            name="hand-management",
            description="Expose the Hand abstraction while separating identity, reference joins, and live execution custody.",
            instructions=(
                "Account and Team own identity, profiles, authorization and participation. "
                "The Hands facade exposes execution resources and keeps only stable business "
                "reference joins. Open hands-control when concrete Session custody matters."
            ),
            children=[HandsControl()],
        )


class TaskAuthority(Role):
    def __init__(self) -> None:
        super().__init__(
            name="task-authority",
            description="Own Project Task lifecycle and dependency semantics without a shadow business graph.",
            instructions=(
                "OC Work (<project>/_work) is authoritative for Task content, lifecycle "
                "and the single business dependency DAG. OC validates Project access, "
                "edge existence, acyclicity and CAS revision, and derives Ready from "
                "completed dependencies. It stores no shadow Task, claim, lease or "
                "execution state."
            ),
            tools=[StructuralFact(
                name="authority-oc-work",
                description=(
                    "OC Work owns Project Task content, lifecycle and dependency DAG in the Object DB."
                ),
            )],
        )


class TaskAutomation(Role):
    def __init__(self) -> None:
        super().__init__(
            name="task-automation",
            description="Own one automatic Task turn without creating a second business lifecycle.",
            instructions=(
                "Prefect owns Flow Run scheduling, concurrency, retry and durable pause for "
                "one automatic Task turn. OC persists only Task, Flow Run and Session "
                "reference joins; a Flow Run never owns the business DAG or proves Task "
                "completion. HITL is reflected as a blocked Task plus a paused attempt."
            ),
            tools=[StructuralFact(
                name="provider-prefect",
                description=(
                    "Prefect owns one-Task Flow Run attempts, retries, waits and checkpoints."
                ),
            )],
        )


class HandsControl(Role):
    def __init__(self) -> None:
        super().__init__(
            name="hands-control",
            description="Own the execution-resource facade and Task-to-Session reference seam.",
            instructions=(
                "Hands exposes Agent, Host, Harness and Session lifecycle under the OC grant. "
                "Task Session bindings contain references only: Omnigent retains live Session, "
                "workspace, terminal, transcript, files, usage and control state. Business "
                "Task ordering and completion remain in the Work domain."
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
            description="Separate business Task/DAG authority from one-turn automation custody.",
            instructions=(
                "Open task-authority for Task truth and dependency readiness. Open "
                "task-automation for scheduling, retry and durable pause. Session custody "
                "stays under hand-management/hands-control; the seams share stable refs, "
                "not copied state machines."
            ),
            children=[TaskAuthority(), TaskAutomation()],
        )


class ProductDirection(Role):
    def __init__(self) -> None:
        super().__init__(
            name="product-direction",
            description="Own why work exists, where it belongs, and how acceptance is judged.",
            instructions=(
                "Projects own direction, hierarchy and durable work lines; tags such as goal or area "
                "are inert lenses, while requirements and success conditions remain Project Resources. "
                "The Project Task owns the visible unit of change and its lifecycle. "
                "Do not infer any of these owners from repository directories."
            ),
        )


class KnowledgeContext(Role):
    def __init__(self) -> None:
        super().__init__(
            name="knowledge-context",
            description="Own durable Project Resources while preserving Notebook authority.",
            instructions=(
                "Project Resources own OC long-term documents and memory; Notebook remains the "
                "separate human reading and thinking surface. Open the provider fact only when the physical "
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
                ResidentCapabilities(),
                KnowledgeContext(),
                DeploymentBoundaries(),
            ],
            skills=[Brain()],
        )


__all__ = ["OneCreatorSystem"]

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
            description="Expose the Hand abstraction while keeping Agent Sessions with the Agents.",
            instructions=(
                "Account and Team own identity, profiles, authorization and participation. "
                "An Agent connects to OC over MCP and takes Tasks under a Work lease. OC holds "
                "no Agent Session, Host or execution custody, and reaches an Agent only through "
                "durable Messages delivered by notification adapters."
            ),
            tools=[StructuralFact(
                name="agent-pull",
                description=(
                    "Agents claim Tasks over MCP; OC keeps leases, progress and questions, "
                    "never the Agent's Session, terminal, files or transcript."
                ),
            )],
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
                "completed dependencies. Work also holds the one exclusive execution "
                "lease per Task, so only its holder may complete an automatic Task."
            ),
            tools=[StructuralFact(
                name="authority-oc-work",
                description=(
                    "OC Work owns Project Task content, lifecycle, dependency DAG and "
                    "execution leases in the Object DB."
                ),
            )],
        )


class TaskAutomation(Role):
    def __init__(self) -> None:
        super().__init__(
            name="task-automation",
            description="Run automatic Tasks through Agents that claim them, with no scheduler in OC.",
            instructions=(
                "OC runs no scheduler, flow engine or Agent Session. A ready automatic Task "
                "is offered to Agents; one claims it and holds a lease that it renews by "
                "reporting progress. An unrenewed lease expires and the Task is offered "
                "again; a question parks the lease until a person answers. Automations "
                "that live on Agents are recorded by OC and never triggered by it."
            ),
            tools=[StructuralFact(
                name="lease-dispatch",
                description=(
                    "Work offers ready automatic Tasks, hands one exclusive lease per Task "
                    "and completes the Task only through the holder's evidence-gated submit."
                ),
            )],
        )


class WorkLifecycle(Role):
    def __init__(self) -> None:
        super().__init__(
            name="work-lifecycle",
            description="Separate business Task/DAG authority from how automatic Tasks reach Agents.",
            instructions=(
                "Open task-authority for Task truth and dependency readiness. Open "
                "task-automation for how automatic Tasks reach Agents through leases. "
                "Agents keep their own Sessions; the seams share stable refs, not "
                "copied state machines."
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
            description="Own durable Project Resources.",
            instructions=(
                "Project Resources own OC long-term documents and memory. A person's own "
                "notes tool is outside OC and never an OC authority."
            ),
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

"""Runtime is a first-class OC Role for managed Agent execution inventory."""

from contexture import Role, Tool


class RuntimeCapabilities(Tool):
    def __init__(self) -> None:
        super().__init__(name="capabilities", description="Read runtime provider capabilities and availability.", read_only=True)

    async def invoke(self):
        return self.channels.runtime_api.capabilities()


class RuntimeHosts(Tool):
    def __init__(self) -> None:
        super().__init__(name="hosts", description="List sanitized Agent runtime hosts.", read_only=True)

    async def invoke(self):
        return self.channels.runtime_api.hosts()


class RuntimeHostGet(Tool):
    def __init__(self) -> None:
        super().__init__(name="host-get", description="Read one sanitized Agent runtime host.", read_only=True)

    async def invoke(self, ref: str):
        return self.channels.runtime_api.host(ref)


class RuntimeHarnesses(Tool):
    def __init__(self) -> None:
        super().__init__(name="harnesses", description="List runtime Harness capabilities globally or for one Host.", read_only=True)

    async def invoke(self, host_ref: str | None = None):
        return self.channels.runtime_api.harnesses(host_ref)


class RuntimeSessions(Tool):
    def __init__(self) -> None:
        super().__init__(name="sessions", description="List sanitized Agent Sessions without transcript or filesystem data.", read_only=True)

    async def invoke(self, limit: int = 100, cursor: str | None = None,
                     include_archived: bool = False, kind: str = "any",
                     provider_project_ref: str | None = None):
        return self.channels.runtime_api.sessions(
            limit=limit, cursor=cursor, include_archived=include_archived,
            kind=kind, provider_project_ref=provider_project_ref,
        )


class RuntimeSessionGet(Tool):
    def __init__(self) -> None:
        super().__init__(name="session-get", description="Read one sanitized Agent Session snapshot.", read_only=True)

    async def invoke(self, ref: str):
        return self.channels.runtime_api.session(ref)


class RuntimeManagedSessionGet(Tool):
    def __init__(self) -> None:
        super().__init__(name="managed-session-get", description="Read a Session through its authorized OC binding.", read_only=True)

    async def invoke(self, binding_id: str):
        return self.channels.runtime_api.managed_session(binding_id)


class RuntimeBindings(Tool):
    def __init__(self) -> None:
        super().__init__(name="bindings", description="List OC-owned managed Session relationships.", read_only=True)

    async def invoke(self, project_ref: str | None = None,
                     include_released: bool = False, limit: int = 200):
        return self.channels.runtime_api.bindings(
            project_ref=project_ref, include_released=include_released, limit=limit,
        )


class RuntimeBindSession(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="bind-session",
            description=(
                "Founder-only adoption of an existing Provider Session into explicit OC business refs."
            ),
        )

    async def invoke(self, provider_session_ref: str, idempotency_key: str, *,
                     project_ref: str | None = None, workitem_ref: str | None = None,
                     card_ref: str | None = None, role_ref: str | None = None,
                     conversation_ref: str | None = None, executor_kind: str | None = None,
                     placement: dict | None = None, autonomy: str = "interactive"):
        return self.channels.runtime_api.bind_session(
            provider_session_ref, project_ref=project_ref, workitem_ref=workitem_ref,
            card_ref=card_ref, role_ref=role_ref, conversation_ref=conversation_ref,
            executor_kind=executor_kind, placement=placement, autonomy=autonomy,
            idempotency_key=idempotency_key,
        )


class RuntimeReleaseBinding(Tool):
    def __init__(self) -> None:
        super().__init__(name="release-binding", description="Release an OC relationship without deleting the Provider Session.")

    async def invoke(self, binding_id: str, expected_revision: int):
        return self.channels.runtime_api.release_binding(
            binding_id, expected_revision=expected_revision,
        )


class RuntimeCreateManagedSession(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="create-managed-session",
            description=(
                "Create and bind one automated Provider Session through a durable intent reservation. "
                "OC compiles the authoritative WorkItem/Role policy into a session-scoped Agent bundle; "
                "the Provider atomically creates the empty Session and binds that Agent before execution."
            ),
        )

    async def invoke(
        self, provider_agent_ref: str | None, executor_kind: str, idempotency_key: str,
        project_ref: str, *, workitem_ref: str | None = None, card_ref: str | None = None,
        role_ref: str | None = None, conversation_ref: str | None = None,
        title: str | None = None, provider_host_ref: str | None = None,
        workspace: str | None = None, model_override: str | None = None,
        reasoning_effort: str | None = None, initial_message: str | None = None,
        autonomy: str = "autonomous",
        agent_spec_revision: str | None = None, policy_revision: str | None = None,
        filesystem_ceiling: str | None = None,
    ):
        return self.channels.runtime_api.create_managed_session(
            provider_agent_ref, executor_kind, idempotency_key,
            project_ref=project_ref, workitem_ref=workitem_ref, card_ref=card_ref,
            role_ref=role_ref, conversation_ref=conversation_ref, title=title,
            provider_host_ref=provider_host_ref, workspace=workspace,
            model_override=model_override, reasoning_effort=reasoning_effort,
            initial_message=initial_message,
            autonomy=autonomy, agent_spec_revision=agent_spec_revision,
            policy_revision=policy_revision, filesystem_ceiling=filesystem_ceiling,
        )


class RuntimeReconcileIntents(Tool):
    def __init__(self) -> None:
        super().__init__(name="reconcile-intents", description="Adopt OC-tagged Session orphans without blind create retries.")

    async def invoke(self, limit: int = 100):
        return self.channels.runtime_api.reconcile_intents(limit=limit)


class RuntimeReconcileBindings(Tool):
    def __init__(self) -> None:
        super().__init__(name="reconcile-bindings", description="Mark bound relationships gone only after an authoritative Provider not-found result.")

    async def invoke(self, limit: int = 100):
        return self.channels.runtime_api.reconcile_bindings(limit=limit)


class RuntimeUpdateManagedSession(Tool):
    def __init__(self) -> None:
        super().__init__(name="update-managed-session", description="Update whitelisted settings on an OC-bound Session.")

    async def invoke(self, binding_id: str, expected_revision: int, *,
                     title: str | None = None, model_override: str | None = None,
                     reasoning_effort: str | None = None):
        return self.channels.runtime_api.update_managed_session(
            binding_id, expected_revision=expected_revision, title=title,
            model_override=model_override, reasoning_effort=reasoning_effort,
        )


class RuntimeInterruptManagedSession(Tool):
    def __init__(self) -> None:
        super().__init__(name="interrupt-managed-session", description="Interrupt an active OC-bound Session.")

    async def invoke(self, binding_id: str, expected_revision: int):
        return self.channels.runtime_api.interrupt_managed_session(
            binding_id, expected_revision=expected_revision,
        )


class RuntimeArchiveManagedSession(Tool):
    def __init__(self) -> None:
        super().__init__(name="archive-managed-session", description="Archive an OC-bound Session in the Provider.")

    async def invoke(self, binding_id: str, expected_revision: int):
        return self.channels.runtime_api.archive_managed_session(
            binding_id, expected_revision=expected_revision,
        )


class RuntimeDeleteManagedSession(Tool):
    def __init__(self) -> None:
        super().__init__(name="delete-managed-session", description="Delete an OC-bound Provider Session and mark its relationship gone.")

    async def invoke(self, binding_id: str, expected_revision: int):
        return self.channels.runtime_api.delete_managed_session(
            binding_id, expected_revision=expected_revision,
        )


class RuntimeHostLinks(Tool):
    def __init__(self) -> None:
        super().__init__(name="host-links", description="List explicit Provider Host to OC Machine identity links.", read_only=True)

    async def invoke(self):
        return self.channels.runtime_api.host_links()


class RuntimeLinkHost(Tool):
    def __init__(self) -> None:
        super().__init__(name="link-host", description="Create or explicitly repair a Provider Host to OC Machine link.")

    async def invoke(self, provider_host_ref: str, machine_ref: str,
                     expected_revision: int | None = None):
        return self.channels.runtime_api.link_host(
            provider_host_ref, machine_ref, expected_revision=expected_revision,
        )


class RuntimeCreateOrchestration(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="create-orchestration",
            description=(
                "Create an OC-owned developer/reviewer/fixer ordering ledger without starting a Session."
            ),
        )

    async def invoke(
        self, project_ref: str, workitem_ref: str, card_ref: str,
        developer_role_ref: str, reviewer_role_ref: str, fixer_role_ref: str,
        idempotency_key: str, max_fixer_rounds: int = 1,
    ):
        return self.channels.runtime_api.create_orchestration(
            project_ref=project_ref, workitem_ref=workitem_ref, card_ref=card_ref,
            developer_role_ref=developer_role_ref,
            reviewer_role_ref=reviewer_role_ref, fixer_role_ref=fixer_role_ref,
            idempotency_key=idempotency_key, max_fixer_rounds=max_fixer_rounds,
        )


class RuntimeOrchestrationGet(Tool):
    def __init__(self) -> None:
        super().__init__(name="orchestration-get", description="Read one OC multi-Session ordering ledger.", read_only=True)

    async def invoke(self, orchestration_id: str):
        return self.channels.runtime_api.orchestration(orchestration_id)


class RuntimeOrchestrationUsage(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="orchestration-usage",
            description=(
                "Aggregate live Omnigent token/cost usage across one OC multi-Session ledger."
            ),
            read_only=True,
        )

    async def invoke(self, orchestration_id: str):
        return self.channels.runtime_api.orchestration_usage(orchestration_id)


class RuntimeOrchestrations(Tool):
    def __init__(self) -> None:
        super().__init__(name="orchestrations", description="List OC multi-Session ordering ledgers.", read_only=True)

    async def invoke(self, project_ref: str | None = None,
                     workitem_ref: str | None = None,
                     include_released: bool = False, limit: int = 200):
        return self.channels.runtime_api.orchestrations(
            project_ref=project_ref, workitem_ref=workitem_ref,
            include_released=include_released, limit=limit,
        )


class RuntimeAppendOrchestrationStep(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="append-orchestration-step",
            description=(
                "CAS-append a content-free Session result edge to a developer/reviewer/fixer ledger."
            ),
        )

    async def invoke(
        self, orchestration_id: str, expected_revision: int, step_key: str,
        kind: str, role_ref: str, binding_id: str, outcome: str,
        evidence_sha256: str, parent_step_key: str | None = None,
        attempt: int = 1,
    ):
        return self.channels.runtime_api.append_orchestration_step(
            orchestration_id, expected_revision=expected_revision,
            step_key=step_key, kind=kind, role_ref=role_ref,
            binding_id=binding_id, outcome=outcome,
            evidence_sha256=evidence_sha256,
            parent_step_key=parent_step_key, attempt=attempt,
        )


class RuntimeCloseOrchestration(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="close-orchestration",
            description=(
                "Close a multi-Session ledger; WorkItem acceptance requires its independent OC receipt."
            ),
        )

    async def invoke(self, orchestration_id: str, expected_revision: int,
                     outcome: str, workitem_acceptance_ref: str | None = None):
        return self.channels.runtime_api.close_orchestration(
            orchestration_id, expected_revision=expected_revision,
            outcome=outcome, workitem_acceptance_ref=workitem_acceptance_ref,
        )


class RuntimeRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="runtime",
            description="Inventory and manage Agent execution Sessions through a provider-neutral boundary.",
            instructions=(
                "Omnigent owns Host/Harness/Session live truth. OC owns business intent and managed bindings. "
                "Never copy transcript, terminal, files, credentials, or absolute paths into OC."
            ),
            tools=[RuntimeCapabilities(), RuntimeHosts(), RuntimeHostGet(), RuntimeHarnesses(),
                   RuntimeSessions(), RuntimeSessionGet(), RuntimeManagedSessionGet(),
                   RuntimeBindings(), RuntimeBindSession(),
                   RuntimeReleaseBinding(), RuntimeCreateManagedSession(), RuntimeReconcileIntents(),
                   RuntimeReconcileBindings(),
                   RuntimeUpdateManagedSession(), RuntimeInterruptManagedSession(),
                   RuntimeArchiveManagedSession(), RuntimeDeleteManagedSession(),
                   RuntimeHostLinks(), RuntimeLinkHost(),
                   RuntimeCreateOrchestration(), RuntimeOrchestrationGet(),
                   RuntimeOrchestrationUsage(), RuntimeOrchestrations(),
                   RuntimeAppendOrchestrationStep(),
                   RuntimeCloseOrchestration()],
        )


__all__ = ["RuntimeRole"]

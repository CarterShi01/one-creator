"""Hands tools: Omnigent inventory plus Task-to-Session relationships."""

from contexture import Role, Tool


class RuntimeCapabilities(Tool):
    def __init__(self) -> None:
        super().__init__(name="capabilities", description="Read Omnigent provider availability.", read_only=True)

    async def invoke(self):
        return self.channels.hands_api.capabilities()


class RuntimeHosts(Tool):
    def __init__(self) -> None:
        super().__init__(name="hosts", description="List sanitized Omnigent Hosts.", read_only=True)

    async def invoke(self):
        return self.channels.hands_api.hosts()


class RuntimeHostGet(Tool):
    def __init__(self) -> None:
        super().__init__(name="host-get", description="Read one sanitized Omnigent Host.", read_only=True)

    async def invoke(self, ref: str):
        return self.channels.hands_api.host(ref)


class RuntimeHarnesses(Tool):
    def __init__(self) -> None:
        super().__init__(name="harnesses", description="List Omnigent Harness capabilities.", read_only=True)

    async def invoke(self, host_ref: str | None = None):
        return self.channels.hands_api.harnesses(host_ref)


class RuntimeSessions(Tool):
    def __init__(self) -> None:
        super().__init__(name="sessions", description="List sanitized Omnigent Sessions.", read_only=True)

    async def invoke(self, limit: int = 100, cursor: str | None = None,
                     include_archived: bool = False, kind: str = "any",
                     provider_project_ref: str | None = None):
        return self.channels.hands_api.sessions(
            limit=limit, cursor=cursor, include_archived=include_archived,
            kind=kind, provider_project_ref=provider_project_ref,
        )


class RuntimeSessionGet(Tool):
    def __init__(self) -> None:
        super().__init__(name="session-get", description="Read one sanitized Omnigent Session.", read_only=True)

    async def invoke(self, ref: str):
        return self.channels.hands_api.session(ref)


class RuntimeSessionProgress(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="session-progress",
            description="Read bounded live progress for one Omnigent Session.",
            read_only=True,
        )

    async def invoke(self, ref: str, after: str | None = None, limit: int = 20):
        return self.channels.hands_api.session_progress(ref, after=after, limit=limit)


class RuntimePendingElicitations(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="pending-elicitations",
            description="Read pending human questions for one Omnigent Session.",
            read_only=True,
        )

    async def invoke(self, ref: str):
        return self.channels.hands_api.pending_elicitations(ref)


class RuntimeSendSessionMessage(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="send-session-message",
            description="Deliver an idempotent message to a manually controlled Session.",
        )

    async def invoke(self, ref: str, message: str, idempotency_key: str,
                     interrupt: bool = False):
        return self.channels.hands_api.send_session_message(
            ref, message, idempotency_key=idempotency_key, interrupt=interrupt,
        )


class RuntimeAnswerElicitation(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="answer-elicitation",
            description="Resolve a pending Omnigent human question.",
        )

    async def invoke(self, ref: str, elicitation_ref: str, action: str,
                     content: dict | None = None):
        return self.channels.hands_api.answer_elicitation(
            ref, elicitation_ref, action=action, content=content,
        )


class RuntimeInterruptSession(Tool):
    def __init__(self) -> None:
        super().__init__(name="interrupt-session", description="Interrupt the active Session turn.")

    async def invoke(self, ref: str):
        return self.channels.hands_api.interrupt_session(ref)


class RuntimeStopSession(Tool):
    def __init__(self) -> None:
        super().__init__(name="stop-session", description="Stop a manually controlled Session.")

    async def invoke(self, ref: str):
        return self.channels.hands_api.stop_session(ref)


class RuntimeHostLinks(Tool):
    def __init__(self) -> None:
        super().__init__(name="host-links", description="List Omnigent Host to OC Machine links.", read_only=True)

    async def invoke(self):
        return self.channels.hands_api.host_links()


class RuntimeLinkHost(Tool):
    def __init__(self) -> None:
        super().__init__(name="link-host", description="Create or repair an Omnigent Host to OC Machine link.")

    async def invoke(self, provider_host_ref: str, machine_ref: str,
                     expected_revision: int | None = None):
        return self.channels.hands_api.link_host(
            provider_host_ref, machine_ref, expected_revision=expected_revision,
        )


class TaskSessions(Tool):
    def __init__(self) -> None:
        super().__init__(name="task-sessions", description="List Omnigent Sessions attached to a Task.", read_only=True)

    async def invoke(self, project: str, task_id: str,
                     include_released: bool = False, limit: int = 100):
        return self.channels.task_sessions_api.list(
            project, task_id, include_released=include_released, limit=limit,
        )


class TaskSessionGet(Tool):
    def __init__(self) -> None:
        super().__init__(name="task-session-get", description="Read a Task relationship joined to live Omnigent state.", read_only=True)

    async def invoke(self, binding_id: str):
        return self.channels.task_sessions_api.get(binding_id)


class StartTaskSession(Tool):
    def __init__(self) -> None:
        super().__init__(name="start-task-session", description="Start a registered-Agent Omnigent Session for one Task.")

    async def invoke(
        self, project: str, task_id: str, idempotency_key: str,
        provider_agent_ref: str, provider_host_ref: str | None = None,
        workspace: str | None = None, initial_message: str | None = None,
        model_override: str | None = None, reasoning_effort: str | None = None,
        dispatch_initial: bool = False,
    ):
        return self.channels.task_sessions_api.create_manual(
            project, task_id, idempotency_key,
            provider_agent_ref=provider_agent_ref, provider_host_ref=provider_host_ref,
            workspace=workspace, initial_message=initial_message,
            model_override=model_override, reasoning_effort=reasoning_effort,
            dispatch_initial=dispatch_initial,
        )


class AttachTaskSession(Tool):
    def __init__(self) -> None:
        super().__init__(name="attach-task-session", description="Attach an existing Omnigent Session to a Task.")

    async def invoke(self, project: str, task_id: str,
                     provider_session_ref: str, idempotency_key: str):
        return self.channels.task_sessions_api.attach(
            project, task_id, provider_session_ref, idempotency_key,
        )


class ReleaseTaskSession(Tool):
    def __init__(self) -> None:
        super().__init__(name="release-task-session", description="Release a Task relationship without changing the Omnigent Session.")

    async def invoke(self, binding_id: str):
        return self.channels.task_sessions_api.release(binding_id)


class ActivateTaskSession(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="activate-task-session",
            description=(
                "Enter Task collaboration in an attached human Session and deliver "
                "its Context contract."
            ),
        )

    async def invoke(self, binding_id: str, expected_revision: int | None = None):
        return self.channels.task_sessions_api.activate(
            binding_id, expected_revision=expected_revision,
        )


class HandsRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="hands",
            description="Observe Omnigent execution and connect Sessions to Project Tasks.",
            instructions=(
                "Omnigent owns Agent, Host, Harness and Session lifecycle truth. "
                "OC only owns Host identity links and Task-to-Session relationships."
            ),
            tools=[
                RuntimeCapabilities(), RuntimeHosts(), RuntimeHostGet(), RuntimeHarnesses(),
                RuntimeSessions(), RuntimeSessionGet(), RuntimeSessionProgress(),
                RuntimePendingElicitations(), RuntimeSendSessionMessage(),
                RuntimeAnswerElicitation(), RuntimeInterruptSession(), RuntimeStopSession(),
                RuntimeHostLinks(), RuntimeLinkHost(),
                TaskSessions(), TaskSessionGet(), StartTaskSession(), AttachTaskSession(),
                ActivateTaskSession(), ReleaseTaskSession(),
            ],
        )


__all__ = ["HandsRole"]

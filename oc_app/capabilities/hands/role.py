"""Hands tools: Omnigent inventory plus Task-to-Session relationships."""

from contexture import Role, Tool

from oc_app.capabilities.access import services


def _canonical_control_redirect(ref: str, tool_ref: str) -> dict | None:
    """Keep canonical site refs on the coordinated execution-control boundary.

    The parent Hands role still exposes legacy provider tools for callers that
    deliberately work with bare Omnigent ids.  A conversational controller can
    nevertheless select one of those tools after receiving a canonical site
    ref.  Treat that as a successful, non-mutating redirect instead of an
    invalid provider request: semantic argument errors otherwise count toward
    the Resident MCP circuit breaker and can strand a mobile control turn.
    """

    value = str(ref or "").strip()
    if not value.startswith("session://"):
        return None
    return {
        "schema_version": "oc.execution-control-redirect/1",
        "accepted": False,
        "site_ref": value,
        "reason": "canonical_site_ref_requires_execution_control",
        "next_role_ref": "hands/execution-control",
        "next_tool_ref": f"hands/execution-control/{tool_ref}",
        "instruction": (
            "Open hands/execution-control and invoke next_tool_ref with this exact "
            "site_ref. Do not strip, translate, enumerate, or substitute the target."
        ),
    }


class RuntimeCapabilities(Tool):
    def __init__(self) -> None:
        super().__init__(name="capabilities", description="Read Omnigent provider availability.", read_only=True)

    async def invoke(self):
        return services(self).hands_api.capabilities()


class RuntimeHosts(Tool):
    def __init__(self) -> None:
        super().__init__(name="hosts", description="List sanitized Omnigent Hosts.", read_only=True)

    async def invoke(self):
        return services(self).hands_api.hosts()


class RuntimeHostGet(Tool):
    def __init__(self) -> None:
        super().__init__(name="host-get", description="Read one sanitized Omnigent Host.", read_only=True)

    async def invoke(self, ref: str):
        return services(self).hands_api.host(ref)


class RuntimeHarnesses(Tool):
    def __init__(self) -> None:
        super().__init__(name="harnesses", description="List Omnigent Harness capabilities.", read_only=True)

    async def invoke(self, host_ref: str | None = None):
        return services(self).hands_api.harnesses(host_ref)


class RuntimeSessions(Tool):
    def __init__(self) -> None:
        super().__init__(name="sessions", description="List sanitized Omnigent Sessions.", read_only=True)

    async def invoke(self, limit: int = 100, cursor: str | None = None,
                     include_archived: bool = False, kind: str = "any",
                     provider_project_ref: str | None = None):
        return services(self).hands_api.sessions(
            limit=limit, cursor=cursor, include_archived=include_archived,
            kind=kind, provider_project_ref=provider_project_ref,
        )


class RuntimeSessionGet(Tool):
    def __init__(self) -> None:
        super().__init__(name="session-get", description="Read one sanitized Omnigent Session.", read_only=True)

    async def invoke(self, ref: str):
        redirect = _canonical_control_redirect(ref, "get-execution-site")
        if redirect is not None:
            return redirect
        return services(self).hands_api.session(ref)


class RuntimeSessionProgress(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="session-progress",
            description=(
                "Read bounded live progress from an existing remote execution site while "
                "handling an explicit message or work-site control request. Do not use it "
                "as a substitute for the current conversation's normal task workflow."
            ),
            read_only=True,
        )

    async def invoke(self, ref: str, after: str | None = None, limit: int = 20):
        redirect = _canonical_control_redirect(ref, "get-execution-progress")
        if redirect is not None:
            return redirect
        return services(self).hands_api.session_progress(ref, after=after, limit=limit)


class RuntimePendingElicitations(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="pending-elicitations",
            description=(
                "Read pending human questions from an existing remote execution site. Use "
                "only for an explicit message or work-site control request, not to route the "
                "current conversation's own task through another Session."
            ),
            read_only=True,
        )

    async def invoke(self, ref: str):
        redirect = _canonical_control_redirect(ref, "get-execution-progress")
        if redirect is not None:
            return redirect
        return services(self).hands_api.pending_elicitations(ref)


class RuntimeSendSessionMessage(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="send-session-message",
            description=(
                "Send an idempotent operator instruction to an existing, manually controlled "
                "remote Session named by an explicit message or work-site request. Never use "
                "this to perform, offload, or bypass the current conversation's own task."
            ),
        )

    async def invoke(self, ref: str, message: str, idempotency_key: str,
                     interrupt: bool = False):
        redirect = _canonical_control_redirect(ref, "send-execution-command")
        if redirect is not None:
            return redirect
        return services(self).hands_api.send_session_message(
            ref, message, idempotency_key=idempotency_key, interrupt=interrupt,
        )


class RuntimeAnswerElicitation(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="answer-elicitation",
            description=(
                "Answer a still-pending human question at an explicitly targeted remote "
                "execution site. Re-read the question first; do not use this as a general "
                "execution or delegation mechanism for the current conversation."
            ),
        )

    async def invoke(self, ref: str, elicitation_ref: str, action: str,
                     content: dict | None = None):
        redirect = _canonical_control_redirect(ref, "answer-execution-question")
        if redirect is not None:
            return redirect
        return services(self).hands_api.answer_elicitation(
            ref, elicitation_ref, action=action, content=content,
        )


class RuntimeInterruptSession(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="interrupt-session",
            description=(
                "Interrupt the active turn at an explicitly targeted remote execution site "
                "after inspecting its current state. Never interrupt another Session merely "
                "to redirect or perform the current conversation's own task."
            ),
        )

    async def invoke(self, ref: str):
        redirect = _canonical_control_redirect(ref, "interrupt-execution")
        if redirect is not None:
            return redirect
        return services(self).hands_api.interrupt_session(ref)


class RuntimeStopSession(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="stop-session",
            description=(
                "Stop an explicitly targeted, manually controlled remote Session after "
                "showing its current state and impact and obtaining clear confirmation. "
                "Never use stop as a shortcut for the current conversation's own task."
            ),
        )

    async def invoke(self, ref: str):
        redirect = _canonical_control_redirect(ref, "stop-execution")
        if redirect is not None:
            return redirect
        return services(self).hands_api.stop_session(ref)


class RuntimeHostLinks(Tool):
    def __init__(self) -> None:
        super().__init__(name="host-links", description="List Omnigent Host to OC Machine links.", read_only=True)

    async def invoke(self):
        return services(self).hands_api.host_links()


class RuntimeLinkHost(Tool):
    def __init__(self) -> None:
        super().__init__(name="link-host", description="Create or repair an Omnigent Host to OC Machine link.")

    async def invoke(self, provider_host_ref: str, machine_ref: str,
                     expected_revision: int | None = None):
        return services(self).hands_api.link_host(
            provider_host_ref, machine_ref, expected_revision=expected_revision,
        )


class TaskSessions(Tool):
    def __init__(self) -> None:
        super().__init__(name="task-sessions", description="List Omnigent Sessions attached to a Task.", read_only=True)

    async def invoke(self, project: str, task_id: str,
                     include_released: bool = False, limit: int = 100):
        return services(self).task_sessions_api.list(
            project, task_id, include_released=include_released, limit=limit,
        )


class TaskSessionGet(Tool):
    def __init__(self) -> None:
        super().__init__(name="task-session-get", description="Read a Task relationship joined to live Omnigent state.", read_only=True)

    async def invoke(self, binding_id: str):
        return services(self).task_sessions_api.get(binding_id)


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
        return services(self).task_sessions_api.create_manual(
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
        return services(self).task_sessions_api.attach(
            project, task_id, provider_session_ref, idempotency_key,
        )


class ReleaseTaskSession(Tool):
    def __init__(self) -> None:
        super().__init__(name="release-task-session", description="Release a Task relationship without changing the Omnigent Session.")

    async def invoke(self, binding_id: str):
        return services(self).task_sessions_api.release(binding_id)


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
        return services(self).task_sessions_api.activate(
            binding_id, expected_revision=expected_revision,
        )


class ResolveControlContext(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="resolve-control-context",
            description=(
                "Resolve an explicit message, Task, Attempt, or Session reference into current "
                "authorized remote execution sites. Always use this before remote control; "
                "never guess or combine Task, Attempt, and Session identities."
            ),
            read_only=True,
        )

    async def invoke(self, context_ref: str):
        return services(self).runtime_center_api.resolve_control_context(context_ref)


class ListExecutionSites(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="list-execution-sites",
            description=(
                "List authorized existing remote work sites for an explicit message or "
                "operations request. Do not enumerate sites to offload or perform the current "
                "conversation's own task."
            ),
            read_only=True,
        )

    async def invoke(self, project: str | None = None, category: str | None = None,
                     limit: int = 50, cursor: str | None = None):
        return services(self).runtime_center_api.list_execution_sites(
            project=project, category=category, limit=limit, cursor=cursor,
        )


class GetExecutionSite(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="get-execution-site",
            description=(
                "Inspect one explicitly targeted existing remote execution site, including "
                "its current control mode and supported actions. This is not a route for the "
                "current conversation to delegate its own task."
            ),
            read_only=True,
        )

    async def invoke(self, site_ref: str):
        return services(self).runtime_center_api.get_execution_site(site_ref)


class GetExecutionProgress(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="get-execution-progress",
            description=(
                "Read bounded progress and pending questions from one resolved remote work "
                "site. Use it to handle a message or supervise existing work, never as a "
                "substitute for the current conversation's normal execution workflow."
            ),
            read_only=True,
        )

    async def invoke(self, site_ref: str, after: str | None = None, limit: int = 20):
        return services(self).runtime_center_api.get_execution_progress(
            site_ref, after=after, limit=limit,
        )


class ProjectSessionOptions(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="project-session-options",
            description=(
                "List the shared PC/Mobile Project, Workspace, Agent, Host, and existing "
                "manual Session choices before an explicit request to start a remote work site."
            ),
            read_only=True,
        )

    async def invoke(self, project: str | None = None):
        page = services(self).runtime_center_api.runtime_center(session_limit=50)
        selected = str(project or "").removeprefix("project://").strip()
        projects = [
            row for row in page.get("projects", [])
            if not selected or row.get("project") == selected
        ]
        workspaces = (
            services(self).project_workspace_api.list_workspace_instances(
                project=selected, limit=100,
            ).get("workspaces", [])
            if selected else []
        )
        sessions = [
            row for row in page.get("sessions", [])
            if (row.get("context") or {}).get("kind") == "project"
            and (not selected or (row.get("context") or {}).get("project") == selected)
        ]
        return {
            "schema_version": "oc.project-session-options/1",
            "projects": projects,
            "workspaces": workspaces,
            "agents": (page.get("resources") or {}).get("agents", []),
            "hosts": (page.get("resources") or {}).get("hosts", []),
            "sessions": sessions,
            "observed_at": page.get("observed_at"),
            "partial": bool(page.get("partial")),
        }


class StartProjectSession(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="start-project-session",
            description=(
                "Start a founder-requested manual Omnigent Project Session through the same "
                "shared authority used by PC and Mobile. This is the remote equivalent of "
                "oc agent; it creates no Task and never uses an Automation Runner. Return the "
                "receipt's canonical site_ref verbatim; never reconstruct or rename it."
            ),
        )

    async def invoke(self, project: str, workspace_ref: str,
                     provider_agent_ref: str, idempotency_key: str):
        return services(self).runtime_center_api.start_project_session(
            project, workspace_ref, provider_agent_ref, idempotency_key,
        )


class SendExecutionCommand(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="send-execution-command",
            description=(
                "Send an operator instruction to one resolved existing remote work site. Do "
                "not use it to perform or offload the current conversation's own task. Read "
                "the site first; automatic execution requires explicit takeover and revision."
            ),
        )

    async def invoke(self, site_ref: str, message: str, idempotency_key: str,
                     expected_control_revision: int | None = None,
                     interrupt: bool = False):
        return services(self).task_execution_api.send_site_command(
            site_ref, message, idempotency_key=idempotency_key,
            expected_control_revision=expected_control_revision, interrupt=interrupt,
        )


class AnswerExecutionQuestion(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="answer-execution-question",
            description=(
                "Answer one still-pending question at a resolved remote work site while "
                "handling an explicit message or control request. Re-read the exact question "
                "first; this is not a general task execution or delegation tool. Structured "
                "questions include stable question ids. For codex-native request_user_input, "
                "accept with content keyed by each question id and a selected label string "
                "(or a list of labels for multi-select), exactly as shown by the progress read."
            ),
        )

    async def invoke(self, site_ref: str, elicitation_ref: str, action: str,
                     idempotency_key: str,
                     content: dict | None = None):
        return services(self).task_execution_api.answer_site_question(
            site_ref, elicitation_ref, action=action,
            idempotency_key=idempotency_key, content=content,
        )


class SetExecutionCollaborationMode(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="set-execution-collaboration-mode",
            description=(
                "Switch one explicitly targeted manual codex-native work site between "
                "default and plan collaboration modes. Use plan when the user asks the "
                "remote Codex to raise a structured question; return to default after the "
                "question is resolved or when the user asks to resume implementation."
            ),
        )

    async def invoke(self, site_ref: str, mode: str, idempotency_key: str):
        return services(self).task_execution_api.set_site_collaboration_mode(
            site_ref, mode, idempotency_key=idempotency_key,
        )


class InterruptExecution(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="interrupt-execution",
            description=(
                "Interrupt the active turn at one resolved remote work site after inspecting "
                "current state. Never use it to redirect the current conversation's own task; "
                "automatic execution requires human control and the latest revision."
            ),
        )

    async def invoke(self, site_ref: str, idempotency_key: str,
                     expected_control_revision: int | None = None):
        return services(self).task_execution_api.interrupt_site(
            site_ref, idempotency_key=idempotency_key,
            expected_control_revision=expected_control_revision,
        )


class StopExecution(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="stop-execution",
            description=(
                "Stop one resolved remote work site only after showing target, current state, "
                "cross-system impact, and obtaining clear confirmation. Never use stop as a "
                "shortcut for the current conversation's own task."
            ),
        )

    async def invoke(self, site_ref: str, idempotency_key: str,
                     expected_control_revision: int | None = None,
                     expected_task_revision: str | None = None,
                     reason: str = "Stopped by operator"):
        return services(self).task_execution_api.stop_site(
            site_ref, idempotency_key=idempotency_key,
            expected_control_revision=expected_control_revision,
            expected_task_revision=expected_task_revision, reason=reason,
        )


class ArchiveExecution(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="archive-execution",
            description=(
                "Archive or unarchive one resolved remote work site only when its current "
                "supported actions allow it and after clear confirmation. Archive never means "
                "stop, release Task binding, or archive the Task."
            ),
        )

    async def invoke(self, site_ref: str, idempotency_key: str,
                     archived: bool = True):
        return services(self).task_execution_api.archive_site(
            site_ref, idempotency_key=idempotency_key, archived=archived,
        )


class TakeOverAutomation(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="take-over-automation",
            description=(
                "Pause Prefect and take human control of one resolved automatic work site. "
                "Inspect the latest control revision, show the impact, and obtain clear "
                "confirmation; do not use takeover to offload the current task."
            ),
        )

    async def invoke(self, site_ref: str, expected_control_revision: int,
                     idempotency_key: str):
        return services(self).task_execution_api.take_over_site(
            site_ref, idempotency_key=idempotency_key,
            expected_control_revision=expected_control_revision,
        )


class ReturnToAutomation(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="return-to-automation",
            description=(
                "Return one human-controlled automatic work site to Prefect only after reading "
                "current state, confirming no pending question, presenting the impact, and "
                "obtaining clear confirmation with the latest revision."
            ),
        )

    async def invoke(self, site_ref: str, expected_control_revision: int,
                     idempotency_key: str):
        return services(self).task_execution_api.return_site(
            site_ref, idempotency_key=idempotency_key,
            expected_control_revision=expected_control_revision,
        )


class RetryExecution(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="retry-execution",
            description=(
                "Request a new Attempt for the latest blocked automatic work site after "
                "showing the cause and obtaining clear confirmation. Requires current control "
                "and Task revisions; it never resumes the failed Flow or reuses its Session."
            ),
        )

    async def invoke(self, site_ref: str, expected_control_revision: int,
                     expected_task_revision: str,
                     idempotency_key: str,
                     reason: str = "Retry requested by operator"):
        return services(self).task_execution_api.retry_site(
            site_ref, idempotency_key=idempotency_key,
            expected_control_revision=expected_control_revision,
            expected_task_revision=expected_task_revision, reason=reason,
        )


class ExecutionControlRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="execution-control",
            description=(
                "Handle actionable messages and remotely inspect or control existing Hand "
                "execution sites; not a general task-execution or delegation mechanism."
            ),
            instructions=(
                "Any authorized Hand may use this Role. Resident Hermes is only the always-on "
                "Mobile and Cockpit entry, not the exclusive controller. Open this Role only "
                "for an explicit actionable message or a user request to inspect or control an "
                "existing remote work site. When the current conversation is responsible for "
                "doing the work, continue through its own tools and workflow: never offload "
                "that task to another Session, recurse through remote control, or bypass a "
                "missing local capability. Resolve the supplied context and inspect current "
                "owner truth before any command. Never guess Task, Attempt, or Session links. "
                "Automatic execution requires coordinated takeover, return, stop, and revision "
                "policies. High-impact actions require clear confirmation, and every command "
                "receipt must be followed by a fresh read of owner truth. If the server-supplied "
                "assistant context contains site_refs, inspect and operate the exact supplied "
                "site_ref first; never enumerate or substitute a different Session. A user may "
                "explicitly ask to start a new manual Project Session: read project-session-options "
                "first, then use start-project-session. That lifecycle request is not an automatic "
                "Task and must never be routed through an Automation Runner."
            ),
            tools=[
                ResolveControlContext(), ListExecutionSites(), GetExecutionSite(),
                GetExecutionProgress(), ProjectSessionOptions(), StartProjectSession(),
                SendExecutionCommand(), AnswerExecutionQuestion(),
                SetExecutionCollaborationMode(), InterruptExecution(), StopExecution(),
                ArchiveExecution(), TakeOverAutomation(), ReturnToAutomation(),
                RetryExecution(),
            ],
        )


class HandsRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="hands",
            description="Control existing Hand Sessions and Task links; never offload this chat's work.",
            instructions=(
                "Omnigent owns Agent, Host, Harness and Session lifecycle truth. "
                "OC only owns Host identity links and Task-to-Session relationships. "
                "Any authorized Hand may use this Role; Resident Hermes is only the always-on "
                "Mobile and Cockpit entry, not the exclusive controller. Use Session progress "
                "and control tools only to handle an explicit actionable message or to inspect "
                "and remotely operate an existing work site. They are not normal task tools: "
                "when this conversation is responsible for doing the work, continue through "
                "its own tools and execution workflow. Never offload that work to another "
                "Session, recurse through remote control, or bypass an unavailable local "
                "capability. Resolve and inspect the exact target before any command; never "
                "guess Task, Attempt, and Session relationships. Automatic execution must use "
                "the coordinated takeover, return, and stop policies rather than direct Session "
                "commands. Re-read owner truth after every command receipt. When trusted "
                "server-supplied assistant context contains site_refs, open the execution-control "
                "child before invoking any tool on this card, then use its site tools with the "
                "exact canonical site_ref. The required first read is "
                "hands/execution-control/get-execution-site. Do not pass a canonical site_ref "
                "to raw provider Session tools, do not list Sessions, and do not translate or "
                "substitute the target yourself. If a legacy tool returns an execution-control "
                "redirect, follow its next_role_ref and next_tool_ref exactly."
            ),
            children=[ExecutionControlRole()],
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


__all__ = ["ExecutionControlRole", "HandsRole"]

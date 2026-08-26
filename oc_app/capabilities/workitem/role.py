"""Contexture WorkItem capability backed only by WorkItemAPI.

The capability declares progressive disclosure and maps Tool arguments to the
module's public façade. It owns no repositories, ports, or business decisions.
"""

from contexture import Role, Tool

from .context_role import WorkItemContextRole


class ListWorkItems(Tool):
    def __init__(self) -> None:
        super().__init__(name="list-workitems", description="List WorkItems, optionally within a Project.", read_only=True)

    async def invoke(self, project: str | None = None) -> dict:
        return self.channels.workitem_api.list_workitems(project)


class GetWorkItem(Tool):
    def __init__(self) -> None:
        super().__init__(name="get-workitem", description="Read one WorkItem by stable ref.", read_only=True)

    async def invoke(self, workitem_ref: str) -> dict:
        return self.channels.workitem_api.get_workitem(workitem_ref)


class CreateWorkItem(Tool):
    def __init__(self) -> None:
        super().__init__(name="create-workitem", description="Create a WorkItem and bind its host execution root.")

    async def invoke(self, project_ref: str, title: str, objective: str, labels: dict,
                     request_id: str | None = None, goal_refs: list[str] | None = None,
                     success_criteria: list[str] | None = None, constraints: list[str] | None = None,
                     execution_policy: dict | None = None, autonomy: str | None = None,
                     ask: dict | None = None) -> dict:
        return self.channels.workitem_api.create_workitem(
            project_ref=project_ref, title=title, objective=objective, labels=labels,
            request_id=request_id, goal_refs=goal_refs,
            success_criteria=success_criteria, constraints=constraints,
            execution_policy=execution_policy, autonomy=autonomy, ask=ask)


class UpdateWorkItem(Tool):
    def __init__(self) -> None:
        super().__init__(name="update-workitem", description="CAS-update editable WorkItem business fields.")

    async def invoke(self, workitem_ref: str, expected_revision: int, title: str | None = None,
                     objective: str | None = None, goal_refs: list[str] | None = None,
                     success_criteria: list[str] | None = None, constraints: list[str] | None = None,
                     labels: dict | None = None, execution_policy: dict | None = None,
                     autonomy: str | None = None, ask: dict | None = None) -> dict:
        return self.channels.workitem_api.update_workitem(
            workitem_ref=workitem_ref, expected_revision=expected_revision,
            title=title, objective=objective, goal_refs=goal_refs,
            success_criteria=success_criteria, constraints=constraints, labels=labels,
            execution_policy=execution_policy, autonomy=autonomy, ask=ask)


class AppendWorkItemLedger(Tool):
    def __init__(self) -> None: super().__init__(name="append-workitem-ledger", description="Append de-duplicated WorkItem concern evidence under CAS.")
    async def invoke(self, workitem_ref: str, expected_revision: int, entries: list[dict] | None = None,
                     card_ref: str | None = None) -> dict:
        return self.channels.workitem_api.append_ledger(
            workitem_ref=workitem_ref, expected_revision=expected_revision,
            entries=entries, card_ref=card_ref)


class AcknowledgeWorkItemLedger(Tool):
    def __init__(self) -> None: super().__init__(name="acknowledge-workitem-ledger", description="Acknowledge broken WorkItem concerns under CAS.")
    async def invoke(self, workitem_ref: str, expected_revision: int, indexes: list[int] | None = None) -> dict:
        return self.channels.workitem_api.acknowledge_ledger(
            workitem_ref=workitem_ref, expected_revision=expected_revision, indexes=indexes)


class RecordWorkItemPlanner(Tool):
    def __init__(self) -> None: super().__init__(name="record-workitem-planner", description="Record the planner provenance for an active WorkItem.")
    async def invoke(self, workitem_ref: str, planner_ref: str | None = None) -> dict:
        return self.channels.workitem_api.record_planner(
            workitem_ref=workitem_ref, planner_ref=planner_ref)


class BindWorkItemRuntime(Tool):
    def __init__(self) -> None: super().__init__(name="bind-workitem-runtime", description="Persist one Host execution binding result under CAS.")
    async def invoke(self, workitem_ref: str, binding_state: str, expected_revision: int,
                     root_card_ref: str | None = None, last_error: str | None = None) -> dict:
        return self.channels.workitem_api.bind_runtime(
            workitem_ref=workitem_ref, binding_state=binding_state,
            root_card_ref=root_card_ref, last_error=last_error,
            expected_revision=expected_revision)


class AcceptWorkItem(Tool):
    def __init__(self) -> None: super().__init__(name="accept-workitem", description="Accept a WorkItem after Host evidence gates pass.")
    async def invoke(self, workitem_ref: str, artifact_index_ref: str, expected_revision: int) -> dict:
        return self.channels.workitem_api.accept_workitem(
            workitem_ref=workitem_ref, artifact_index_ref=artifact_index_ref,
            expected_revision=expected_revision)


class CancelWorkItem(Tool):
    def __init__(self) -> None: super().__init__(name="cancel-workitem", description="Cancel Host execution descendants before terminal WorkItem transition.")
    async def invoke(self, workitem_ref: str, expected_revision: int) -> dict:
        return self.channels.workitem_api.cancel_workitem(
            workitem_ref=workitem_ref, expected_revision=expected_revision)


class StartWeeklyReflux(Tool):
    """Start the sole surviving fixed learning producer under founder control."""

    def __init__(self) -> None:
        super().__init__(name="start-weekly-reflux", description="Create fixed weekly learning-reflux WorkItems from the Storage pending snapshot.")

    async def invoke(self, run_id: str) -> dict:
        return self.channels.workitem_api.start_weekly_reflux(run_id)


class WorkItemRole(Role):
    def __init__(self) -> None:
        super().__init__(name="workitem", description="Own WorkItem business scope, ledger, and execution binding.",
                         instructions="Host approval/audit wraps all writes. Backlog, receipt and retirement are explicit Host ports; missing ports fail closed. Enter the `context` child Role when planning, resuming, handing off, producing evidence, or accepting work in its Work Unit.",
                         children=[WorkItemContextRole()],
                         tools=[ListWorkItems(), GetWorkItem(), CreateWorkItem(), UpdateWorkItem(),
                                AppendWorkItemLedger(), AcknowledgeWorkItemLedger(), RecordWorkItemPlanner(),
                                BindWorkItemRuntime(), AcceptWorkItem(), CancelWorkItem(), StartWeeklyReflux()])

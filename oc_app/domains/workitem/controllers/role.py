"""WorkItem controllers with explicit Host runtime ports.

The aggregate model owns CAS and business rules.  Backlog, Work Unit materialization,
artifact evidence, receipts and retirement remain host responsibilities and are
provided by Channels only for the commands that need them.
"""

from contexture import Role, Tool

from ..use_cases import (accept_workitem, acknowledge_ledger, append_ledger, bind_runtime,
                         cancel_workitem, create_workitem, record_planner, update_workitem)
from oc_app.use_cases.work_lifecycle.reflux import start as start_reflux

from .context_role import WorkItemContextRole


def _project_exists(tool: Tool, ref: str) -> bool:
    try:
        tool.channels.project_repository.project(ref.removeprefix("project://"))
    except (KeyError, ValueError):
        return False
    return True


def _goal_exists(tool: Tool, ref: str) -> bool:
    try:
        tool.channels.goal_repository.goal(ref.removeprefix("goal://"))
    except (KeyError, ValueError):
        return False
    return True


def _port(tool: Tool, name: str):
    value = tool.channels.workitem_runtime_ports.get(name)
    if not callable(value):
        raise RuntimeError("WorkItem Host port is not configured: %s" % name)
    return value


class ListWorkItems(Tool):
    def __init__(self) -> None:
        super().__init__(name="list-workitems", description="List WorkItems, optionally within a Project.", read_only=True)

    async def invoke(self, project: str | None = None) -> dict:
        rows = self.channels.workitem_repository.items(project)
        return {"count": len(rows), "workitems": [row.model_dump(mode="json") for row in rows]}


class GetWorkItem(Tool):
    def __init__(self) -> None:
        super().__init__(name="get-workitem", description="Read one WorkItem by stable ref.", read_only=True)

    async def invoke(self, workitem_ref: str) -> dict:
        return self.channels.workitem_repository.item(workitem_ref).model_dump(mode="json")


class CreateWorkItem(Tool):
    def __init__(self) -> None:
        super().__init__(name="create-workitem", description="Create a WorkItem and bind its host execution root.")

    async def invoke(self, project_ref: str, title: str, objective: str, labels: dict,
                     request_id: str | None = None, goal_refs: list[str] | None = None,
                     success_criteria: list[str] | None = None, constraints: list[str] | None = None,
                     execution_policy: dict | None = None, autonomy: str | None = None,
                     ask: dict | None = None) -> dict:
        # Resolve required Host ports before the aggregate is written. A
        # missing Backlog/Context port must not leave a new pending WorkItem
        # behind merely because the controller was invoked against an
        # uncomposed application root.
        ensure_context_unit = _port(self, "ensure_context_unit")
        bind_root = _port(self, "bind_root")
        repository = self.channels.workitem_repository
        result = create_workitem(
            repository, project_ref=project_ref, title=title, objective=objective, labels=labels,
            created_by_ref=self.channels.workitem_created_by_ref, request_id=request_id,
            now=self.channels.workitem_clock, project_exists=lambda ref: _project_exists(self, ref),
            goal_exists=lambda ref: _goal_exists(self, ref), goal_refs=goal_refs,
            success_criteria=success_criteria, constraints=constraints,
            execution_policy=execution_policy, autonomy=autonomy, ask=ask)
        item = repository.item(result["ref"])
        if result["deduped"]:
            return {**result, "workitem": item.model_dump(mode="json")}
        ensure_context_unit(item.model_dump(mode="json"), self.channels.workitem_created_by_ref)

        def persist(manifest: dict, *, binding_state: str, root_card_ref: str | None,
                    last_error: str | None) -> dict:
            saved = bind_runtime(repository, workitem_ref=manifest["ref"], binding_state=binding_state,
                                 root_card_ref=root_card_ref, last_error=last_error,
                                 expected_revision=manifest["revision"], now=self.channels.workitem_clock)
            return repository.item(saved["ref"]).model_dump(mode="json")

        bound = bind_root(item.model_dump(mode="json"), persist)
        return {**result, "workitem": bound}


class UpdateWorkItem(Tool):
    def __init__(self) -> None:
        super().__init__(name="update-workitem", description="CAS-update editable WorkItem business fields.")

    async def invoke(self, workitem_ref: str, expected_revision: int, title: str | None = None,
                     objective: str | None = None, goal_refs: list[str] | None = None,
                     success_criteria: list[str] | None = None, constraints: list[str] | None = None,
                     labels: dict | None = None, execution_policy: dict | None = None,
                     autonomy: str | None = None, ask: dict | None = None) -> dict:
        return update_workitem(self.channels.workitem_repository, workitem_ref=workitem_ref,
                               expected_revision=expected_revision, now=self.channels.workitem_clock,
                               goal_exists=lambda ref: _goal_exists(self, ref), title=title, objective=objective,
                               goal_refs=goal_refs, success_criteria=success_criteria,
                               constraints=constraints, labels=labels,
                               execution_policy=execution_policy, autonomy=autonomy, ask=ask)


class AppendWorkItemLedger(Tool):
    def __init__(self) -> None: super().__init__(name="append-workitem-ledger", description="Append de-duplicated WorkItem concern evidence under CAS.")
    async def invoke(self, workitem_ref: str, expected_revision: int, entries: list[dict] | None = None,
                     card_ref: str | None = None) -> dict:
        return append_ledger(self.channels.workitem_repository, workitem_ref=workitem_ref,
                             expected_revision=expected_revision, entries=entries,
                             card_ref=card_ref, now=self.channels.workitem_clock)


class AcknowledgeWorkItemLedger(Tool):
    def __init__(self) -> None: super().__init__(name="acknowledge-workitem-ledger", description="Acknowledge broken WorkItem concerns under CAS.")
    async def invoke(self, workitem_ref: str, expected_revision: int, indexes: list[int] | None = None) -> dict:
        return acknowledge_ledger(self.channels.workitem_repository, workitem_ref=workitem_ref,
                                  expected_revision=expected_revision, indexes=indexes,
                                  now=self.channels.workitem_clock)


class RecordWorkItemPlanner(Tool):
    def __init__(self) -> None: super().__init__(name="record-workitem-planner", description="Record the planner provenance for an active WorkItem.")
    async def invoke(self, workitem_ref: str, planner_ref: str | None = None) -> dict:
        return record_planner(self.channels.workitem_repository, workitem_ref=workitem_ref,
                              planner_ref=planner_ref, now=self.channels.workitem_clock)


class BindWorkItemRuntime(Tool):
    def __init__(self) -> None: super().__init__(name="bind-workitem-runtime", description="Persist one Host execution binding result under CAS.")
    async def invoke(self, workitem_ref: str, binding_state: str, expected_revision: int,
                     root_card_ref: str | None = None, last_error: str | None = None) -> dict:
        return bind_runtime(self.channels.workitem_repository, workitem_ref=workitem_ref,
                            binding_state=binding_state, root_card_ref=root_card_ref,
                            last_error=last_error, expected_revision=expected_revision,
                            now=self.channels.workitem_clock)


class AcceptWorkItem(Tool):
    def __init__(self) -> None: super().__init__(name="accept-workitem", description="Accept a WorkItem after Host evidence gates pass.")
    async def invoke(self, workitem_ref: str, artifact_index_ref: str, expected_revision: int) -> dict:
        ports = self.channels.workitem_runtime_ports
        return accept_workitem(self.channels.workitem_repository, workitem_ref=workitem_ref,
                               artifact_index_ref=artifact_index_ref, expected_revision=expected_revision,
                               now=self.channels.workitem_clock, card_done=_port(self, "card_done"),
                               orphan_gate=_port(self, "orphan_gate"), artifact_index=_port(self, "artifact_index"),
                               receipt=_port(self, "receipt"), harvest=_port(self, "harvest"),
                               retire_context=ports.get("retire_context"))


class CancelWorkItem(Tool):
    def __init__(self) -> None: super().__init__(name="cancel-workitem", description="Cancel Host execution descendants before terminal WorkItem transition.")
    async def invoke(self, workitem_ref: str, expected_revision: int) -> dict:
        ports = self.channels.workitem_runtime_ports
        return cancel_workitem(self.channels.workitem_repository, workitem_ref=workitem_ref,
                               expected_revision=expected_revision, now=self.channels.workitem_clock,
                               cancel_subgraph=_port(self, "cancel_subgraph"), receipt=_port(self, "receipt"),
                               retire_context=ports.get("retire_context"))


class StartWeeklyReflux(Tool):
    """Start the sole surviving fixed learning producer under founder control."""

    def __init__(self) -> None:
        super().__init__(name="start-weekly-reflux", description="Create fixed weekly learning-reflux WorkItems from the Storage pending snapshot.")

    async def invoke(self, run_id: str) -> dict:
        if not self.channels.caller().founder:
            raise PermissionError("founder role is required for weekly reflux")
        return start_reflux(self.channels, run_id=run_id)


class WorkItemRole(Role):
    def __init__(self) -> None:
        super().__init__(name="workitem", description="Own WorkItem business scope, ledger, and execution binding.",
                         instructions="Host approval/audit wraps all writes. Context, Backlog, evidence, receipt and retirement are explicit Host ports; missing ports fail closed. The `context` child Role compiles a WorkItem's bounded context pack.",
                         children=[WorkItemContextRole()],
                         tools=[ListWorkItems(), GetWorkItem(), CreateWorkItem(), UpdateWorkItem(),
                                AppendWorkItemLedger(), AcknowledgeWorkItemLedger(), RecordWorkItemPlanner(),
                                BindWorkItemRuntime(), AcceptWorkItem(), CancelWorkItem(), StartWeeklyReflux()])

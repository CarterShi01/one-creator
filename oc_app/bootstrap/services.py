"""Migration composition for OC App application services.

Construction is deliberately cheap: repositories do not open SQLite until a
use case invokes them, so Contexture check/list remain I/O-free.
"""

from __future__ import annotations

from datetime import datetime, timezone
import os
from pathlib import Path

from contexture import Channels

from ..modules.goal.adapters import ObjectDbGoalRepository
from ..modules.goal.application import GoalApplication
from ..modules.goal.context_storage import GoalContextStorage
from ..modules.project.adapters import ObjectDbProjectBindingRepository, ObjectDbProjectRepository
from ..modules.project.application import ProjectApplication
from ..modules.project.application.binding import ProjectBindingApplication
from ..modules.project.context_storage import ProjectContextStorage
from ..modules.project.adapters.declarations import catalog as project_declarations
from ..modules.project_intent.adapters import ObjectDbProjectIntentRepository
from ..modules.project_intent.application import ProjectIntentApplication
from ..modules.project_adoption.adapters import ObjectDbAdoptionRepository
from ..modules.project_adoption.application import ProjectAdoptionApplication
from ..modules.account.adapters import users as account_users
from ..modules.account.application import AccountApplication
from ..modules.account.domain import AccountActor
from ..modules.account.adapters import credentials as account_credentials
from ..modules.account.adapters import session_tokens as account_session_tokens
from ..modules.workitem.adapters import ObjectDbWorkItemRepository
from ..modules.workitem.application import WorkItemActor, WorkItemApplication, WorkItemRuntimePorts
from ..modules.work.adapters import KanboardWorkStore
from ..modules.work.application import WorkActor, WorkApplication
from ..modules.work_plan.adapters import DeclaredProfileCatalog, KanboardPlanStore
from ..modules.work_plan.application import PlanningActor, WorkPlanApplication
from ..modules.execution.adapters import plan_gateway as execution_plan_gateway
from ..modules.execution.adapters import (
    CallableActivityPlacement,
    DeclaredExecutionProfiles,
    NativeExecutionEngine,
    ObjectDbExecutionOrchestrationRepository,
)
from ..modules.execution.application import (
    ExecutionActor, ExecutionApplication, ExecutionGrantCompiler,
    ExecutionOrchestrationApplication,
)
from ..modules.team.adapters import ContextureProfileCatalog, JsonDraftRepository, YamlSquadRepository
from ..modules.team.application import TeamActor, TeamApplication
from ..modules.schedule.adapters import FileScheduleOwnership, HermesScheduleProvider
from ..modules.schedule.application import ScheduleActor, ScheduleApplication
from ..modules.agent_run.adapters import HermesAgentRuntime
from ..modules.agent_run.application import AgentRunApplication
from ..modules.agent_run.api import AgentRunActor
from ..modules.distribution.adapters import (
    MetadataAuditSink, PrebuiltReleaseCatalog, ShellLauncherRenderer,
)
from ..modules.distribution.application import DistributionApplication
from ..modules.audit.adapters import ObjectDbReceiptRepository
from ..modules.audit.application import AuditApplication
from ..modules.audit.api import AuditActor
from ..capabilities.team import declarations as team_declarations
from substrate.machines.adapters import MachineDeclarationRepository
from substrate.machines.application import MachineCatalog
from ..modules.operations.adapters import (
    OperationsDeclarationRepository,
    PersistedOperationsProjection,
)
from ..modules.operations.application import OperationsApplication
from ..platform.connectors import configured_gateway
from ..modules.notebook.adapters import MarkdownGitNotebook
from ..modules.notebook.application import NotebookApplication
from ..modules.activity.adapters import (
    ObjectDbActivityRepository, RuntimeActivityProjection, YamlActivityPolicy,
)
from ..modules.activity.application import ActivityApplication
from ..modules.activity.api import ActivityActor
from ..modules.workspace.adapters import DeskFactory, StorageWorkUnitRepository
from ..modules.workspace.application import WorkspaceApplication
from ..modules.workspace.api import WorkspaceActor
from ..modules.memory.adapters import MarkdownMemoryRepository
from ..modules.memory.application import MemoryApplication
from ..modules.memory.api import MemoryActor
from ..modules.conversation.adapters import ConversationRepository
from ..modules.conversation.application import ConversationApplication
from ..modules.conversation.api import ConversationActor
from hands.control.adapters import ObjectDbHandsRepository
from hands.control.application import HandsActor, HandsApplication
from hands.providers.omnigent import configured_hands_provider, materialize_execution_grant
from hands.task_sessions import TaskSessionActor, TaskSessionApplication
from hands.task_sessions.repository import TaskSessionRepository
from automation import AutomationAttemptRepository, TaskAutomationApplication
from storage.api import StorageCatalog
from ..platform.invocation.principal import Caller, caller_from_current_principal
from ..modules.workitem.application import runtime_ports


class ApplicationServices(Channels):
    def __init__(self, *, goal_db_path: str | Path | None = None,
                 activity_db_path: str | Path | None = None, activity_clock=None,
                 storage_root: str | Path | None = None, principal: str | None = None,
                 allowed_projects: tuple[str, ...] | None = None, founder: bool | None = None,
                 memory_project: str | None = None, project_intent_clock=None,
                 workitem_clock=None, workitem_runtime_ports: dict | None = None,
                 activity_panorama_facts=None,
                 hands_inventory_source: str | None = None) -> None:
        self._test_principal = principal
        self._test_allowed_projects = tuple(allowed_projects or ())
        self._test_founder = bool(founder)
        self._test_memory_project = memory_project or ""
        self.activity_clock = activity_clock or (
            lambda: datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        )
        catalog = StorageCatalog(storage_root=storage_root)
        self._storage_catalog = catalog
        self.workspace_repository = StorageWorkUnitRepository(catalog)
        self.workspace_api = WorkspaceApplication(
            DeskFactory(catalog), self.workspace_repository,
            actor=lambda: WorkspaceActor(
                principal_id=self.caller().principal_id,
                allowed_projects=self.caller().allowed_projects,
                founder=self.caller().founder,
            ),
        )
        self.project_intent_clock = project_intent_clock or self.activity_clock
        self.goal_repository = ObjectDbGoalRepository(goal_db_path)
        self.goal_api = GoalApplication(
            self.goal_repository,
            context_storage=GoalContextStorage(catalog),
            context_authorize=self._authorize_goal_context,
        )
        self.project_repository = ObjectDbProjectRepository(goal_db_path)
        self.project_binding_repository = ObjectDbProjectBindingRepository(goal_db_path)
        self.project_binding_api = ProjectBindingApplication(
            self.project_repository, self.project_binding_repository,
            actor_ref=lambda: self.caller().ref,
            clock=self.activity_clock,
        )
        self.project_api = ProjectApplication(
            self.project_repository,
            self.goal_api,
            context_storage=ProjectContextStorage(catalog),
            context_authorize=self._authorize_project_context,
            binding=self.project_binding_api,
        )
        self.work_api = WorkApplication(
            KanboardWorkStore(),
            actor=lambda: WorkActor(
                principal_id=self.caller().principal_id,
                founder=self.caller().founder,
                allowed_projects=self.caller().allowed_projects,
            ),
            project_lookup=self.project_api.get_project,
        )
        account_credentials.configure_project_api(self.project_api)
        account_session_tokens.configure_project_api(self.project_api)
        self.account_api = AccountApplication(
            account_users,
            account_credentials,
            self.project_api,
            actor=lambda: AccountActor(
                principal_id=self.caller().principal_id,
                founder=self.caller().founder,
            ),
            session_tokens=account_session_tokens,
        )
        self.project_intent_repository = ObjectDbProjectIntentRepository(goal_db_path)
        self.project_intent_api = ProjectIntentApplication(
            self.project_intent_repository,
            self.project_api,
            actor_ref=lambda: self.caller().ref,
            clock=self.project_intent_clock,
        )
        self.project_adoption_repository = ObjectDbAdoptionRepository(goal_db_path)
        self.project_adoption_api = ProjectAdoptionApplication(
            self.project_adoption_repository,
            actor_ref=lambda: self.caller().ref,
            clock=self.activity_clock,
            goal_api=self.goal_api,
            project_api=self.project_api,
            project_intent_api=self.project_intent_api,
        )
        self.workitem_repository = ObjectDbWorkItemRepository(goal_db_path)
        # Team's external capabilities all leave through one gateway, so a
        # third-party credential is custodied there rather than on every hand.
        self.gateway = configured_gateway()
        self.notebook_repository = MarkdownGitNotebook()
        self.notebook_api = NotebookApplication(self.notebook_repository)
        self.activity_repository = ObjectDbActivityRepository(activity_db_path or goal_db_path)
        self.team_api = TeamApplication(
            ContextureProfileCatalog(
                profiles=team_declarations.profile_descriptors,
                hands=team_declarations.hand_descriptors,
                profile_body=team_declarations.profile_body,
                skill_body=team_declarations.skill_body,
            ),
            YamlSquadRepository(),
            JsonDraftRepository(),
            actor=lambda: TeamActor(
                principal_id=self.caller().principal_id,
                founder=self.caller().founder,
                allowed_projects=self.caller().allowed_projects,
            ),
            clock=self.activity_clock,
        )
        project_declarations.configure_team_view(self.team_api)
        self.machine_declarations = MachineDeclarationRepository()
        self.operations_declarations = OperationsDeclarationRepository(
            runtime_kinds=lambda: {hand.name for hand in self.team_api.hand_descriptors()}
        )
        operational_projection = PersistedOperationsProjection(
            runtime_source=lambda: getattr(self, "hands_inventory_source", "activity"),
            runtime_snapshot=lambda: self.runtime_activity_projection.snapshot(
                self.activity_repository.nodes(), self.activity_repository.machines()
            ),
        )
        self.infrastructure_api = MachineCatalog(self.machine_declarations)
        self.operations_api = OperationsApplication(
            self.operations_declarations, operational_projection,
        )
        self.agent_run_api = AgentRunApplication(
            HermesAgentRuntime(),
            actor=lambda: AgentRunActor(
                subject=self.caller().principal_id,
                founder=self.caller().founder,
                allowed_projects=self.caller().allowed_projects,
            ),
        )
        self.hands_provider = configured_hands_provider()
        self.task_sessions_repository = TaskSessionRepository(goal_db_path)
        self.task_sessions_api = TaskSessionApplication(
            self.work_api, self.hands_provider, self.task_sessions_repository,
            actor=lambda: TaskSessionActor(
                principal_id=self.caller().principal_id,
                founder=self.caller().founder,
                allowed_projects=self.caller().allowed_projects,
            ),
            clock=self.activity_clock,
        )
        self.automation_repository = AutomationAttemptRepository(goal_db_path)
        self.automation_api = TaskAutomationApplication(
            self.work_api, self.task_sessions_api, self.automation_repository,
            clock=self.activity_clock,
        )
        self.hands_repository = ObjectDbHandsRepository(goal_db_path)
        self.execution_grant_compiler = ExecutionGrantCompiler()
        self.hands_api = HandsApplication(
            self.hands_provider,
            actor=lambda: HandsActor(
                principal_id=self.caller().principal_id,
                founder=self.caller().founder,
                allowed_projects=self.caller().allowed_projects,
            ),
            repository=self.hands_repository,
            clock=self.activity_clock,
            machine_exists=lambda ref: ref in self.machine_declarations.machine_refs(),
            execution_grant_factory=lambda **request: self.execution_grant_compiler.compile(
                self.workitem_api.get_workitem(str(request["workitem_ref"])),
                **request,
                machine_platform=str(
                    self.machine_declarations.resolve(str(request["machine_ref"])).get("platform") or ""
                ),
            ),
            agent_spec_factory=materialize_execution_grant,
            managed_create_mode=os.environ.get(
                "OC_HANDS_MANAGED_CREATE", "disabled"
            ),
        )
        self.hands_inventory_source = str(
            hands_inventory_source
            if hands_inventory_source is not None
            else os.environ.get("OC_HANDS_INVENTORY_SOURCE", "activity")
        ).strip().lower()
        if self.hands_inventory_source not in {"activity", "shadow", "omnigent"}:
            raise ValueError(
                "OC_HANDS_INVENTORY_SOURCE must be activity, shadow, or omnigent"
            )
        self.runtime_activity_projection = RuntimeActivityProjection(
            self.hands_provider, self.hands_repository,
            owner_ref=lambda: self.caller().ref, clock=self.activity_clock,
        )
        self.schedule_api = ScheduleApplication(
            HermesScheduleProvider(),
            FileScheduleOwnership(),
            self.agent_run_api,
            actor=lambda: ScheduleActor(
                principal_id=self.caller().principal_id,
                founder=self.caller().founder,
            ),
        )
        self.audit_api = AuditApplication(
            ObjectDbReceiptRepository(goal_db_path),
            actor=lambda: AuditActor(self.caller().ref),
        )
        self.distribution_api = DistributionApplication(
            PrebuiltReleaseCatalog(), ShellLauncherRenderer(), MetadataAuditSink(self.audit_api)
        )
        # Panorama joins Activity observations with host-owned declarations and
        # live placement facts.  Keep that projection at the application edge:
        # the injected port returns ``seats``, ``work``, and ``roles`` rather
        # than leaking Infra/Work/Team adapters into the Activity domain.
        self.activity_panorama_facts = activity_panorama_facts
        self.activity_api = ActivityApplication(
            self.activity_repository,
            YamlActivityPolicy(),
            actor=lambda: ActivityActor(self.caller().principal_id),
            clock=self.activity_clock,
            panorama_facts=self.activity_panorama_facts,
            runtime_projection=self.runtime_activity_projection,
            inventory_source=self.hands_inventory_source,
        )
        self.workitem_clock = workitem_clock or self.activity_clock
        supplied_ports = dict(workitem_runtime_ports or {})
        native_runtime_ports = runtime_ports(self)
        native_runtime_ports.update({
            "bind_root": lambda manifest, persist: self.work_plan_api.provision_root(
                manifest, persist
            ),
            "card_done": lambda item: self.execution_api.card_done(
                item.model_dump(mode="json")
            ),
            "cancel_subgraph": lambda item: self.execution_api.cancel_subgraph(
                item.model_dump(mode="json")
            ),
            "execution_views": lambda items: self.work_plan_api.workitem_execution_views(items),
        })
        self.workitem_runtime_ports = {**native_runtime_ports, **supplied_ports}
        self.workitem_api = WorkItemApplication(
            self.workitem_repository,
            self.project_api,
            self.goal_api,
            WorkItemRuntimePorts.from_mapping(self.workitem_runtime_ports),
            created_by_ref=lambda: self.caller().ref,
            clock=self.workitem_clock,
            founder=lambda: self.caller().founder,
            actor=lambda: WorkItemActor(
                principal_id=self.caller().principal_id,
                allowed_projects=self.caller().allowed_projects,
                founder=self.caller().founder,
            ),
            context_workspace=self.workspace_api,
        )
        self.work_plan_api = WorkPlanApplication(
            KanboardPlanStore(unit_path=self.workspace_api.local_work_unit_path),
            self.workitem_api,
            DeclaredProfileCatalog(lambda: set(self.team_api.placements())),
            actor=lambda: PlanningActor(
                principal_id=self.caller().principal_id,
                founder=self.caller().founder,
                allowed_projects=self.caller().allowed_projects,
            ),
        )
        execution_plan_gateway.configure(self.work_plan_api)
        self.execution_orchestration_repository = ObjectDbExecutionOrchestrationRepository(
            goal_db_path
        )
        execution_actor = lambda: ExecutionActor(
            principal_id=self.caller().principal_id,
            founder=self.caller().founder,
            allowed_projects=self.caller().allowed_projects,
        )
        self.execution_orchestration_api = ExecutionOrchestrationApplication(
            self.execution_orchestration_repository,
            actor=execution_actor,
            clock=self.activity_clock,
            workitem_lookup=lambda ref: self.workitem_api.get_workitem(ref),
            binding_lookup=lambda owner, binding_id: (
                value.model_dump(mode="json")
                if (value := self.hands_repository.binding(owner, binding_id)) is not None
                else None
            ),
            session_usage=lambda ref: self.hands_provider.get_session_usage(ref).as_dict(),
            usage_provider_name=lambda: self.hands_provider.name,
        )
        self.execution_api = ExecutionApplication(
            NativeExecutionEngine(),
            self.work_plan_api,
            self.workitem_api,
            CallableActivityPlacement(
                self.activity_api.schedulable
            ),
            DeclaredExecutionProfiles(self.team_api.placements),
            actor=execution_actor,
            clock=self.activity_clock,
            orchestration_service=self.execution_orchestration_api,
        )
        # Content authorities remain Storage-owned.  Request identity is read
        # from Contexture at invocation time; these explicit values exist only
        # for isolated controller tests that do not stand up an MCP server.
        self.memory_repository = MarkdownMemoryRepository(catalog)
        self.memory_api = MemoryApplication(
            self.memory_repository,
            self.workspace_api,
            actor=lambda: MemoryActor(
                principal_id=self.caller().principal_id,
                allowed_projects=self.caller().allowed_projects,
                founder=self.caller().founder,
                selected_project=self.caller().memory_project,
            ),
        )
        self.project_adoption_api.workitem_api = self.workitem_api
        self.project_adoption_api.memory_api = self.memory_api
        self.conversation_repository = ConversationRepository()
        self.conversation_api = ConversationApplication(
            self.conversation_repository,
            actor=lambda: ConversationActor(self.caller().principal_id),
        )

    def _authorize_goal_context(self, slug: str, write: bool) -> None:
        caller = self.caller()
        goal = self.goal_repository.goal(slug)
        if not caller.founder and goal.owner_ref != caller.ref:
            raise PermissionError(f"goal://{slug}")

    def _authorize_project_context(self, slug: str, write: bool) -> None:
        caller = self.caller()
        if not caller.founder and slug not in set(caller.allowed_projects):
            raise PermissionError(f"project://{slug}")

    def caller(self) -> Caller:
        return caller_from_current_principal(
            test_principal=self._test_principal,
            test_allowed_projects=self._test_allowed_projects,
            test_founder=self._test_founder,
            test_memory_project=self._test_memory_project,
        )

    @property
    def memory_principal(self) -> str:
        return self.caller().principal_id

    @property
    def project_intent_created_by_ref(self) -> str:
        return self.caller().ref

    @property
    def workitem_created_by_ref(self) -> str:
        """Compatibility for WorkPlan/Execution code awaiting its migration."""
        return self.caller().ref

    @property
    def memory_allowed_projects(self) -> tuple[str, ...]:
        return self.caller().allowed_projects

    @property
    def memory_founder(self) -> bool:
        return self.caller().founder

    @property
    def memory_project(self) -> str:
        return self.caller().memory_project

# Contexture currently names its injected service container ``channels``.
# Keep the established class name while module slices migrate to typed APIs.
OneCreatorChannels = ApplicationServices

__all__ = ["ApplicationServices", "OneCreatorChannels"]

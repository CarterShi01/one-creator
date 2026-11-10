"""Migration composition for OC App application services.

Construction is deliberately cheap: repositories do not open SQLite until a
use case invokes them, so Contexture check/list remain I/O-free.
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path

from ..modules.project.adapters import (
    ObjectDbKnowledgePromotionRepository, ObjectDbProjectBindingRepository, ObjectDbProjectRepository,
    ObjectDbProjectWorkspaceRepository,
)
from ..modules.project.application import (
    ProjectApplication, ProjectKnowledgeActor, ProjectKnowledgeApplication,
    ProjectWorkspaceActor, ProjectWorkspaceApplication,
)
from ..modules.project.application.binding import ProjectBindingApplication
from ..modules.project.context_storage import ProjectContextStorage
from ..modules.project.adapters.content_storage import ContentProjectContextStorage
from ..modules.project.adapters.resource_search import ProjectResourceSearch
from ..modules.project.adapters.declarations import catalog as project_declarations
from ..modules.project_intent.adapters import ObjectDbProjectIntentRepository
from ..modules.project_intent.application import ProjectIntentApplication
from ..modules.reconciliation.adapters import ObjectDbReconciliationRepository
from ..modules.reconciliation.application import ReconciliationApplication
from ..modules.account.adapters import users as account_users
from ..modules.account.application import AccountApplication
from ..modules.account.domain import AccountActor, PERMISSION_IDS
from ..modules.account.adapters import credentials as account_credentials
from ..modules.account.adapters import device_authorizations as account_device_authorizations
from ..modules.account.adapters import session_tokens as account_session_tokens
from ..modules.account.adapters import oauth as account_oauth
from ..modules.account.adapters.sql_store import AccountStore
from ..modules.authorization.adapters import AccountPrincipalDirectory, SqlAuthorizationRepository
from ..modules.authorization.application import AuthorizationService
from ..modules.authorization.domain.model import AccessRequest, ResourceScope
from ..modules.work.adapters import (
    ObjectDbLeaseRepository, ObjectDbPlanReceiptRepository, ObjectDbWorkStore,
)
from ..modules.work.application import (
    LeaseMessages, WorkActor, WorkApplication, WorkLeaseApplication,
)
from ..modules.work.application.lease_messages import PRODUCER_ID as WORK_DISPATCH_PRODUCER
from ..modules.work.policies import LeaseSettings
from ..modules.team.adapters import (
    ContextureProfileCatalog, ExpertComposeTeamWriter, ExpertNetProfileCatalog,
    JsonDraftRepository,
    JsonTeamOpsRepository, expertcompose_catalog_loader, published_blueprint_loader,
)
from ..modules.team.application import TeamActor, TeamApplication, TeamOpsApplication
from ..modules.team.application.ports import ProfileCatalog
from ..modules.team.providers.skillopt_sleep import SkillOptSleepMCPProvider
from ..modules.team.providers.discovery import DiscoverySources
from ..modules.team.application.acquisition import TeamAcquisition
from ..modules.team.adapters.acquisition_filesystem import AcquisitionRepository
from ..modules.team.providers.capability_checks import CapabilityCheckers
from ..modules.team.providers.capability_registry import (
    CapabilityExecutionAdapter, CapabilityExecutionRegistry,
)
from ..modules.schedule.adapters.filesystem import FileScheduleOwnership
from ..modules.schedule.application import ScheduleActor, ScheduleApplication
from ..modules.plan import PlanAccess
from ..modules.resident.adapters.reports import SqlResidentReportRepository
from ..modules.resident.adapters.configuration import (
    reported_provider_configurations, reported_provider_declarations,
)
from ..modules.resident.application import ResidentApplication, ResidentProviderRegistration
from ..modules.distribution.adapters import (
    MetadataAuditSink, PrebuiltReleaseCatalog, ShellLauncherRenderer,
)
from ..modules.distribution.application import DistributionApplication
from ..modules.audit.adapters import ObjectDbReceiptRepository
from ..modules.audit.application import AuditApplication
from ..modules.audit.api import AuditActor
from ..modules.information.adapters import (
    InformationConnectionCatalog, LazySqliteOutboxStore, MaterialExtractorAdapter,
)
from ..modules.information.application import (
    ContentIngressApplication, ContentOutgressApplication,
)
from ..modules.information.adapters import ObjectDbInformationRepository
from ..modules.information.api import InformationActor
from ..modules.information.application import InformationApplication
from ..modules.message import (
    BoundMessageSink, MessageActor, MessageApplication, ObjectDbMessageRepository,
)
from ..modules.notifications import (
    NotificationActor, NotificationApplication, NotificationFanout, NotificationPublisher,
    ObjectDbNotificationRepository, PyWebPushProvider,
)
from ..modules.notifications.adapters.agent_plugins import configured_agent_notification_publisher
from ..capabilities.team import declarations as team_declarations
from substrate.machines.adapters import MachineDeclarationRepository
from substrate.machines.application import MachineCatalog
from ..modules.operations.adapters import (
    OperationsDeclarationRepository,
    PersistedOperationsProjection,
)
from ..modules.operations.application import InstanceAddress, OperationsApplication
from ..modules.project.adapters.task_context_storage import (
    ContentTaskContextStorage,
)
from hands.control.adapters import ObjectDbHandsRepository
from hands.control.application import HandsActor, HandsApplication
from hands.providers import DisabledHandsProvider, configured_hands_provider
from hands.task_sessions import TaskSessionActor, TaskSessionApplication
from hands.task_sessions.repository import TaskSessionRepository
from automation import (
    AutomationAttemptRepository,
    AutomationControlActor,
    AutomationControlApplication,
    AutomationControlRepository,
    PrefectRuntimeProbe,
    RuntimeCenterApplication,
    TaskExecutionApplication,
    TaskAutomationApplication,
)
from .message_integrations import (
    ProjectKnowledgeMessageProjection,
    configured_message_recipient_ref,
)
from storage.api import content_store_from_env
from .storage import configure_storage
from ..modules.information.adapters.outbox import SqliteInformationUnitOfWork
from ..platform.invocation.principal import (
    Caller,
    caller_from_current_principal,
    is_automation_team_reader,
)
from contexture import current_principal
from ..platform.storage_health import StorageHealthApplication
from .live_access import LiveAccessResolver
from .access_administration import ProjectAccessAdministration, TenantAccessAdministration
from ..platform.connectors.agent_gateway import (
    ExternalToolsProjection, ExternalToolStatusRegistry,
)
from .optional_providers import (
    UnavailableScheduleProvider,
    unavailable_runtime_probe,
)
from .runtime_profile import selected_runtime_profile


class ApplicationServices:
    """The in-process OC application graph.

    These objects are direct collaborators shared by MCP and Human HTTP.  They
    have no transport lifecycle of their own; outbound connections live on the
    separate :class:`OcApplicationRuntime` handle.
    """

    def __init__(self, *, goal_db_path: str | Path | None = None,
                 clock=None,
                 storage_root: str | Path | None = None, principal: str | None = None,
                 allowed_projects: tuple[str, ...] | None = None, founder: bool | None = None,
                 project_intent_clock=None,
                 permissions: frozenset[str] | None = None,
                 storage_catalog=None, sql_runtime=None,
                 content_store=None,
                 account_session_secret=None, account_session_ttl=None,
                 tenant_id: str | None = None,
                 authorization_enforced: bool | None = None,
                 external_tool_status_registry: ExternalToolStatusRegistry | None = None,
                 team_catalog: ProfileCatalog | None = None) -> None:
        if external_tool_status_registry is None:
            from ..capabilities.team.external_mcp.catalog import declared_bindings
            external_tool_status_registry = ExternalToolStatusRegistry(declared_bindings())
        self.external_tools_api = ExternalToolsProjection(external_tool_status_registry)
        self.account_session_secret = (account_session_tokens.secret_from_environment()
                                       if account_session_secret is None else account_session_secret)
        self.account_session_ttl = (account_session_tokens.ttl_from_environment()
                                    if account_session_ttl is None else account_session_ttl)
        self._test_principal = principal
        self._test_allowed_projects = tuple(allowed_projects or ())
        self._test_founder = bool(founder)
        self._test_permissions = frozenset(PERMISSION_IDS if permissions is None else permissions)
        self.tenant_id = str(tenant_id or os.environ.get("OC_TENANT_ID") or "oc").strip()
        self._authorization_enforced = (
            os.environ.get("OC_AUTHORIZATION_ENFORCED") == "1"
            if authorization_enforced is None else bool(authorization_enforced)
        )
        self.clock = clock or (
            lambda: datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        )
        self.runtime_profile = selected_runtime_profile()
        personal = self.runtime_profile == "personal"
        catalog, self.storage_runtime = configure_storage(
            path=goal_db_path, storage_root=storage_root, catalog=storage_catalog, runtime=sql_runtime,
        )
        self.relational = self.storage_runtime.relational
        self._storage_catalog = catalog
        self.storage_health_api = StorageHealthApplication(catalog)
        if content_store is None:
            content_store = content_store_from_env(storage_root=catalog.instance_root)
        self.content_store = content_store
        task_context = ContentTaskContextStorage(self.content_store)
        self.project_content_repository = ContentProjectContextStorage(self.content_store)
        self.project_resource_search = ProjectResourceSearch(self.content_store)

        def context_factory(principal, slug, collection):
            return self.project_content_repository.project_context(
                principal, slug, collection,
            )
        self.project_intent_clock = project_intent_clock or self.clock
        self.project_repository = ObjectDbProjectRepository(factory=self.relational)
        self.project_binding_repository = ObjectDbProjectBindingRepository(factory=self.relational)
        self.project_binding_api = ProjectBindingApplication(
            self.project_repository, self.project_binding_repository,
            actor_ref=lambda: self.caller().ref,
            clock=self.clock,
            authorize_project=self._authorize_project_access,
            on_project_created=self._on_project_created,
        )
        self.project_context_storage = ProjectContextStorage(
            authorize=self._project_context_actor,
            context_factory=context_factory,
            require_content_ready=self.content_store.require_ready,
            policy=lambda slug: self.project_repository.project(slug).document_policy,
            workspace=lambda slug: (
                self.project_workspace_api.get_workspace(slug).get("workspace")
                if hasattr(self, "project_workspace_api") else None
            ),
        )
        self.project_api = ProjectApplication(
            self.project_repository,
            context_storage=self.project_context_storage,
            resource_search=self.project_resource_search,
            task_context=task_context,
            context_authorize=self._authorize_project_context,
            binding=self.project_binding_api,
            access_authorize=self._authorize_project_access,
            authorize_create=self._authorize_project_create,
            visible_projects=self._visible_project_ids,
            actor_ref=lambda: self.caller().ref,
            on_project_created=self._on_project_created,
        )
        expertcompose_url = os.environ.get("OC_EXPERTCOMPOSE_URL", "").strip()
        expertcompose_release = os.environ.get("OC_EXPERTCOMPOSE_RELEASE_ID", "").strip()
        expertcompose_scope = os.environ.get("OC_EXPERTCOMPOSE_SCOPE_REF", "").strip()
        expertcompose_manifest = os.environ.get(
            "OC_EXPERTCOMPOSE_RELEASE_MANIFEST", ""
        ).strip()
        expertcompose_writer = None
        if team_catalog is not None:
            if expertcompose_url or expertcompose_manifest:
                raise ValueError("An injected Team catalog rejects parallel ExpertCompose authority")
        elif expertcompose_url:
            if not expertcompose_scope:
                raise ValueError(
                    "OC_EXPERTCOMPOSE_SCOPE_REF is required with OC_EXPERTCOMPOSE_URL"
                )
            expertcompose_token = os.environ.get("OC_EXPERTCOMPOSE_TOKEN", "")
            expertcompose_timeout = float(
                os.environ.get("OC_EXPERTCOMPOSE_TIMEOUT_SECONDS", "5")
            )
            expertcompose_retries = int(os.environ.get("OC_EXPERTCOMPOSE_RETRIES", "2"))
            team_catalog = ExpertNetProfileCatalog(
                blueprint=expertcompose_catalog_loader(
                    base_url=expertcompose_url,
                    release_id=expertcompose_release,
                    scope_refs=(expertcompose_scope,),
                    token=expertcompose_token,
                    timeout=expertcompose_timeout,
                    retries=expertcompose_retries,
                ),
                hands=team_declarations.hand_descriptors,
            )
            expertcompose_writer = ExpertComposeTeamWriter(
                base_url=expertcompose_url,
                project_id=os.environ.get(
                    "OC_EXPERTCOMPOSE_PROJECT_ID", "one-creator-team"
                ).strip(),
                scope_ref=expertcompose_scope,
                token=expertcompose_token,
                release_id=expertcompose_release,
                timeout=expertcompose_timeout,
                retries=expertcompose_retries,
            )
        elif expertcompose_manifest:
            team_catalog = ExpertNetProfileCatalog(
                blueprint=published_blueprint_loader(expertcompose_manifest),
                hands=team_declarations.hand_descriptors,
            )
        else:
            team_catalog = ContextureProfileCatalog(
                profiles=team_declarations.profile_descriptors,
                hands=team_declarations.hand_descriptors,
                profile_body=team_declarations.profile_body,
                skill_body=team_declarations.skill_body,
            )
        from ..modules.team.adapters.sql_state import TeamSession
        team_session = TeamSession(self.relational)
        self.team_api = TeamApplication(
            team_catalog,
            JsonDraftRepository(factory=self.relational, session=team_session),
            actor=lambda: TeamActor(
                principal_id=self.caller().principal_id,
                founder=self.caller().founder,
                allowed_projects=self.caller().allowed_projects,
                permissions=self.caller().permissions,
            ),
            clock=self.clock,
            authorize=lambda action: self._authorize_tenant_resource(
                action, "team.declaration-governance-learning-usage",
            ),
            expertcompose=expertcompose_writer,
        )
        # Project Types are mandatory Team Role contracts. The selected local
        # or ExpertCompose-backed catalog is the only resolver authority.
        self.project_api.type_role_resolver = self.team_api.resolve_project_types
        team_executions = CapabilityExecutionRegistry()
        self.team_ops_api = TeamOpsApplication(
            catalog=team_catalog,
            team=self.team_api,
            repository=JsonTeamOpsRepository(factory=self.relational,
                exports=self.storage_runtime.files("team.operations")),
            provider=SkillOptSleepMCPProvider(),
            provider_root=catalog.provider_home("skillopt-sleep").path,
            actor=lambda: TeamActor(
                principal_id=self.caller().principal_id,
                founder=self.caller().founder,
                allowed_projects=self.caller().allowed_projects,
                permissions=self.caller().permissions,
            ),
            clock=self.clock,
            executions=team_executions,
        )
        self.team_ops_api.acquisition = TeamAcquisition(
            repository=AcquisitionRepository(factory=self.relational, session=team_session),
            sources=DiscoverySources(),
            checkers=CapabilityCheckers(), team=self.team_api,
            actor=self.team_ops_api.actor, clock=self.clock,
        )
        project_declarations.configure_team_view(self.team_api)
        self.work_api = WorkApplication(
            ObjectDbWorkStore(factory=self.relational),
            actor=lambda: WorkActor(
                principal_id=self.caller().principal_id,
                founder=self.caller().founder,
                allowed_projects=self.caller().allowed_projects,
            ),
            project_lookup=self.project_api.get_project,
            context_storage=task_context,
            team=self.team_api,
            project_slugs=lambda: tuple(row.slug for row in self.project_repository.projects()),
            planning_context_reader=self._planning_context_closure,
            plan_receipts=ObjectDbPlanReceiptRepository(factory=self.relational),
            clock=self.clock,
            access_authorize=self._authorize_project_access,
        )
        self.account_store = AccountStore(factory=self.relational, project_api=self.project_api)
        self.account_oauth = self.account_store.adapter(account_oauth)
        self.audit_api = AuditApplication(
            ObjectDbReceiptRepository(factory=self.relational),
            actor=lambda: AuditActor(self.caller().ref, self.caller().permissions),
            read_authorize=lambda action: self._authorize_tenant_resource(
                action, "audit.receipt",
            ),
        )
        self.account_api = AccountApplication(
            self.account_store.adapter(account_users),
            self.account_store.adapter(account_credentials),
            self.project_api,
            actor=lambda: AccountActor(
                principal_id=self.caller().principal_id,
                founder=self.caller().founder,
                permissions=self.caller().permissions,
            ),
            session_tokens=account_session_tokens,
            device_authorizations=self.account_store.adapter(account_device_authorizations),
            audit=self._audit_account_lifecycle,
        )
        self.authorization_repository = SqlAuthorizationRepository(factory=self.relational)
        self.authorization_api = AuthorizationService(
            repository=self.authorization_repository,
            principals=AccountPrincipalDirectory(self.account_api),
        )
        self.access_resolver = LiveAccessResolver(
            accounts=self.account_api,
            authorization=self.authorization_api,
            tenant_id=self.tenant_id,
        )
        self.access_admin_api = TenantAccessAdministration(
            tenant_id=self.tenant_id,
            accounts=self.account_api,
            authorization=self.authorization_api,
            caller=self.caller,
            clock=self.clock,
        )
        if self._authorization_enforced:
            # Account owns identity lifecycle, while this composition callback
            # keeps Authorization's principal projection synchronized for
            # every transport, including MCP—not only the browser endpoints.
            self.account_api.authorization_reconcile = self.access_admin_api.reconcile_account
            self.account_api.access_administration = self.access_admin_api
        self.project_access_admin_api = ProjectAccessAdministration(
            tenant_id=self.tenant_id,
            authorization=self.authorization_api,
            caller=self.caller,
            clock=self.clock,
        )
        information_repository = ObjectDbInformationRepository(factory=self.relational)
        information_store = LazySqliteOutboxStore(factory=self.relational)
        self.information_api = InformationApplication(
            repository=information_repository,
            ingress=ContentIngressApplication(MaterialExtractorAdapter()),
            outgress=ContentOutgressApplication(information_store, clock=self.clock),
            actor=lambda: InformationActor(
                principal_id=self.caller().principal_id,
                permissions=self.caller().permissions,
            ),
            clock=self.clock,
            processor=None,
            catalog=InformationConnectionCatalog(),
            uow=lambda: SqliteInformationUnitOfWork(self.relational, clock=self.clock),
            authorize=lambda action: self._authorize_tenant_resource(
                action, "information.connector-event-pipeline",
            ),
        )
        self.notification_repository = ObjectDbNotificationRepository(factory=self.relational)
        self.notification_publisher = NotificationPublisher(
            self.notification_repository, PyWebPushProvider.from_environment(), self.clock,
        )
        self.agent_notification_publisher = configured_agent_notification_publisher(clock=self.clock)
        self.notification_fanout = NotificationFanout((
            self.notification_publisher.publish,
            self.agent_notification_publisher.publish,
        ))
        self.notification_api = NotificationApplication(
            self.notification_repository, self.notification_publisher,
            actor=lambda: NotificationActor(self.caller().principal_id, self.caller().founder), clock=self.clock,
        )
        self.message_repository = ObjectDbMessageRepository(factory=self.relational)
        self.message_api = MessageApplication(
            repository=self.message_repository,
            actor=lambda: MessageActor(principal_id=self.caller().principal_id),
            clock=self.clock,
            principal_exists=self.account_api.principal_exists,
            notification_observer=self.notification_fanout.publish,
            audit=self._audit_message,
        )
        self.idea_top3_message_sink = BoundMessageSink(
            self.message_api, "idea_factory.daily",
            configured_message_recipient_ref, self.clock,
        )
        self.project_knowledge_repository = ObjectDbKnowledgePromotionRepository(factory=self.relational)
        self.project_knowledge_api = ProjectKnowledgeApplication(
            repository=self.project_knowledge_repository,
            projects=self.project_repository,
            project_context=self.project_context_storage,
            work=self.work_api,
            actor=lambda: ProjectKnowledgeActor(
                principal_id=self.caller().principal_id,
                founder=self.caller().founder,
                allowed_projects=self.caller().allowed_projects,
            ),
            clock=self.clock,
            authorize=self._authorize_project_context,
            decision_authorize=(
                self._authorize_project_admin if self._authorization_enforced else None
            ),
            messages=ProjectKnowledgeMessageProjection(BoundMessageSink(
                self.message_api, "project.knowledge-promotion",
                configured_message_recipient_ref, self.clock,
            )),
        )
        self.project_api.knowledge = self.project_knowledge_api
        self.team_ops_api.acquisition.delivery_receipts = lambda: (
            self.audit_api.list_receipts(500)["records"]
        )
        self.project_intent_repository = ObjectDbProjectIntentRepository(factory=self.relational)
        self.project_intent_api = ProjectIntentApplication(
            self.project_intent_repository,
            self.project_api,
            actor_ref=lambda: self.caller().ref,
            clock=self.project_intent_clock,
            authorize_project=self._authorize_project_access,
        )
        if personal:
            personal_declarations = (
                Path(__file__).resolve().parents[1]
                / "modules/operations/adapters/declaration_data/personal"
            )
            self.machine_declarations = MachineDeclarationRepository(personal_declarations)
            self.operations_declarations = OperationsDeclarationRepository(
                core=personal_declarations,
                operations_core=personal_declarations,
                gateway_config=personal_declarations / "no-private-gateway.yaml",
                generated_operations=None,
            )
        else:
            self.machine_declarations = MachineDeclarationRepository()
            self.operations_declarations = OperationsDeclarationRepository()
        operational_projection = PersistedOperationsProjection()
        self.infrastructure_api = MachineCatalog(self.machine_declarations)
        self.operations_api = OperationsApplication(
            self.operations_declarations, operational_projection,
            authorize=lambda action: self._authorize_tenant_resource(
                action, "operations.deployed-unit-health",
            ),
        )
        if personal:
            self.hands_provider = DisabledHandsProvider()
        else:
            self.hands_provider = configured_hands_provider()
        self.team_ops_api.acquisition.target_receipts = self._team_target_receipt
        self.hands_repository = ObjectDbHandsRepository(factory=self.relational)
        self.project_workspace_repository = ObjectDbProjectWorkspaceRepository(factory=self.relational)
        self.project_workspace_api = ProjectWorkspaceApplication(
            self.project_workspace_repository,
            actor=lambda: ProjectWorkspaceActor(
                principal_id=self.caller().principal_id,
                founder=self.caller().founder,
                allowed_projects=self.caller().allowed_projects,
                permissions=self.caller().permissions,
            ),
            project_exists=self._project_exists,
            # A Workspace Machine is either declared infrastructure or a
            # device-authorized Client Machine of the caller.
            machine_exists=lambda ref: (
                ref in self.machine_declarations.machine_refs()
                or self.account_api.machine_enrolled(self.caller().principal_id, ref)
            ),
            clock=self.clock,
            binding_evidence=self.project_binding_repository.applied_receipt,
            revoke_binding_evidence=(
                self.project_binding_repository.revoke_applied_receipts
            ),
            runtime_machine_for_host=lambda principal_id, host_ref: (
                link.machine_ref if (
                    link := self.hands_repository.host_link(
                        principal_id if principal_id.startswith("principal://")
                        else f"principal://{principal_id}",
                        "omnigent", host_ref,
                    )
                ) else None
            ),
            runtime_machine_owned=lambda principal_id, machine_ref: (
                self._runtime_machine_owned_by_principal(principal_id, machine_ref)
                or self.account_api.machine_enrolled(principal_id, machine_ref)
            ),
            access_authorize=self._authorize_project_access,
            audit=self._audit_automation_control,
        )
        self.automation_control_repository = AutomationControlRepository(factory=self.relational)
        self.automation_control_api = AutomationControlApplication(
            self.automation_control_repository,
            actor=lambda: AutomationControlActor(
                principal_id=self.caller().principal_id,
                founder=self.caller().founder,
                allowed_projects=self.caller().allowed_projects,
                permissions=self.caller().permissions,
            ),
            project_exists=self._project_exists,
            team=self.team_api,
            project_workspaces=self.project_workspace_api,
            machine_exists=lambda ref: (
                ref in self.machine_declarations.machine_refs()
                or self.account_api.machine_enrolled(self.caller().principal_id, ref)
            ),
            agent_resolver=self._runtime_agent,
            clock=self.clock,
            audit=self._audit_automation_control,
            access_authorize=self._authorize_project_access,
        )
        self.task_sessions_repository = TaskSessionRepository(factory=self.relational)
        self.task_sessions_api = TaskSessionApplication(
            self.work_api, self.hands_provider, self.task_sessions_repository,
            actor=lambda: TaskSessionActor(
                principal_id=self.caller().principal_id,
                founder=self.caller().founder,
                allowed_projects=self.caller().allowed_projects,
                permissions=self.caller().permissions,
            ),
            clock=self.clock,
            workspace_resolver=self.project_workspace_api.resolve_confirmed,
            host_resolver=self._runtime_host_for_current_owner,
            session_owner=self._runtime_session_owned_by_actor,
            access_authorize=self._authorize_project_access,
        )
        self.automation_repository = AutomationAttemptRepository(factory=self.relational)
        prefect_control = None
        if not personal:
            from automation.prefect_control import PrefectAttemptControl
            prefect_control = PrefectAttemptControl()
        self.automation_api = TaskAutomationApplication(
            self.work_api, self.task_sessions_api, self.automation_repository,
            clock=self.clock,
            suspend_flow=(prefect_control.suspend if prefect_control else None),
            resume_flow=(prefect_control.resume if prefect_control else None),
            cancel_flow=(prefect_control.cancel if prefect_control else None),
            audit=self._audit_automation_attempt_control,
        )
        self.hands_api = HandsApplication(
            self.hands_provider,
            actor=lambda: HandsActor(
                principal_id=self.caller().principal_id,
                founder=self.caller().founder,
                allowed_projects=self.caller().allowed_projects,
                permissions=self.caller().permissions,
            ),
            repository=self.hands_repository,
            clock=self.clock,
            machine_exists=lambda ref: ref in self.machine_declarations.machine_refs(),
            audit=self._audit_execution_session_control,
            session_access=self._runtime_session_access,
            machine_enrolled=self.account_api.machine_enrolled,
        )
        self.runtime_center_api = RuntimeCenterApplication(
            self.automation_control_api, self.project_workspace_api,
            self.hands_repository, self.hands_provider,
            self.task_sessions_repository, self.automation_repository,
            prefect_probe=(
                unavailable_runtime_probe(self.clock)
                if personal else PrefectRuntimeProbe(clock=self.clock)
            ),
            project_slugs=lambda: tuple(row.slug for row in self.project_repository.projects()),
            project_allows_new_sessions=lambda slug: (
                (row := self.project_repository.project(slug)) is not None
                and row.status != "archived"
            ),
            task_getter=self.work_api.get_task,
            progress_getter=self.hands_api.session_progress,
            questions_getter=self.hands_api.pending_elicitations,
        )
        self.task_execution_api = TaskExecutionApplication(
            self.work_api, self.task_sessions_api, self.automation_api,
            self.hands_provider, hands=self.hands_api,
            runtime_center=self.runtime_center_api, clock=self.clock,
        )
        self.work_lease_repository = ObjectDbLeaseRepository(factory=self.relational)
        self.work_lease_api = WorkLeaseApplication(
            self.work_api, self.work_lease_repository,
            actor=lambda: WorkActor(
                principal_id=self.caller().principal_id,
                founder=self.caller().founder,
                allowed_projects=self.caller().allowed_projects,
            ),
            clock=self.clock,
            credential=self._credential_facts,
            settings=LeaseSettings.from_environment(),
            attention=LeaseMessages(BoundMessageSink(
                self.message_api, WORK_DISPATCH_PRODUCER,
                configured_message_recipient_ref, self.clock,
            )),
            agent_aliases=self._agent_kind_aliases,
            project_slugs=lambda: tuple(row.slug for row in self.project_repository.projects()),
            audit=self._audit_work_lease,
        )
        self.plan_api = PlanAccess.from_environment()
        self.instance_address_api = InstanceAddress.from_environment(actor=self._human_caller)
        schedule_provider = UnavailableScheduleProvider()
        self.schedule_api = ScheduleApplication(
            schedule_provider,
            FileScheduleOwnership(factory=self.relational),
            actor=lambda: ScheduleActor(
                principal_id=self.caller().principal_id,
                founder=self.caller().founder,
                permissions=self.caller().permissions,
            ),
            capability=self.plan_api.decision,
        )
        self.reconciliation_repository = ObjectDbReconciliationRepository(factory=self.relational)
        self.reconciliation_api = ReconciliationApplication(
            self.reconciliation_repository,
            actor_ref=lambda: self.caller().ref,
            project_api=self.project_api,
            team_api=self.team_api,
            schedule_api=self.schedule_api,
            clock=self.clock,
        )
        reported_declarations = reported_provider_declarations()
        configured_bindings = tuple(
            (f"resident-provider://{item.provider_id}", principal_id)
            for item in reported_declarations
            for principal_id in item.reporter_principal_ids
        )
        self.resident_report_repository = SqlResidentReportRepository(
            factory=self.relational, configured_bindings=configured_bindings,
        )
        # Rebuild the cold descriptors with the repository that will retain
        # their reports.  Configuration parsing itself performs no database I/O.
        reported = reported_provider_configurations(
            self.resident_report_repository, clock=self.clock,
            declarations=reported_declarations,
        )
        resident_registrations = [item.registration for item in reported]
        self.resident_api = ResidentApplication(
            resident_registrations, clock=self.clock, reports=self.resident_report_repository,
            reporter=lambda: self.caller().principal_id,
            result_ref_authorize=self._authorize_resident_result_ref)
        self.distribution_api = DistributionApplication(
            PrebuiltReleaseCatalog(), ShellLauncherRenderer(), MetadataAuditSink(self.audit_api)
        )
    def _planning_context_closure(self, project: str, byte_budget: int) -> dict:
        """Read one Project's Resource closure without changing state."""

        project_row = self.project_api.get_project(project)
        remaining = max(0, min(int(byte_budget), 1_048_576))

        def documents(api, subject_ref: str) -> dict:
            nonlocal remaining
            rows, external, queue, visited = [], [], [""], set()
            try:
                while queue and remaining > 0:
                    path = queue.pop(0)
                    if path in visited:
                        continue
                    visited.add(path)
                    listing = api.list_context(subject_ref, path=path, limit=200)
                    if listing.get("kind") == "external-listing":
                        external.append(listing.get("target"))
                        continue
                    prefix = subject_ref.rstrip("/") + "/context/"
                    for entry in listing.get("entries", []):
                        ref = str(entry.get("ref") or "")
                        relative = ref.removeprefix(prefix).strip("/")
                        if entry.get("kind") in {"collection", "directory"}:
                            if relative:
                                queue.append(relative)
                            continue
                        if not ref or remaining <= 0:
                            continue
                        try:
                            selected = api.read_context(
                                subject_ref, ref=ref, byte_budget=remaining,
                            )
                        except (FileNotFoundError, PermissionError, RuntimeError, ValueError):
                            continue
                        content = str(selected.get("content") or "")
                        remaining = max(0, remaining - len(content.encode("utf-8")))
                        rows.append(selected)
            except (FileNotFoundError, PermissionError, RuntimeError, ValueError) as error:
                return {"available": False, "error": str(error),
                        "documents": rows, "external": external}
            return {"available": True, "documents": rows, "external": external,
                    "truncated": remaining == 0}

        return {
            "project": project_row,
            "project_resources": documents(self.project_api, f"project://{project}"),
        }

    def _project_exists(self, slug: str) -> bool:
        return self.project_repository.project(str(slug)) is not None

    def _runtime_host_for_current_owner(self, machine_ref: str) -> str:
        owner = self.caller().ref
        rows = [row for row in self.hands_repository.host_links_for_machine(
            "omnigent", str(machine_ref)
        ) if row.owner_ref == owner]
        if len(rows) != 1:
            raise RuntimeError(
                f"Machine {machine_ref} requires one Omnigent Host link for {owner}"
            )
        return rows[0].provider_host_ref

    def _runtime_machine_owned_by_principal(
        self, principal_id: str, machine_ref: str,
    ) -> bool:
        owner = (
            principal_id if principal_id.startswith("principal://")
            else f"principal://{principal_id}"
        )
        return any(
            row.owner_ref == owner
            for row in self.hands_repository.host_links_for_machine(
                "omnigent", str(machine_ref),
            )
        )

    def _runtime_session_owned_by_actor(self, actor: object, session: object) -> bool:
        principal = str(getattr(actor, "principal_id", "") or "")
        owner = principal if principal.startswith("principal://") else f"principal://{principal}"
        host_ref = str(getattr(session, "host_ref", "") or "")
        if not principal or not host_ref:
            return False
        return self.hands_repository.host_link(
            owner, getattr(self.hands_provider, "name", ""), host_ref,
        ) is not None

    def _runtime_session_access(self, actor: object, session: object,
                                action: str = "read") -> bool:
        if self._runtime_session_owned_by_actor(actor, session):
            return True
        session_ref = str(getattr(session, "ref", "") or "")
        binding = self.task_sessions_repository.by_session(
            getattr(self.hands_provider, "name", ""), session_ref,
        )
        allowed = bool(
            binding is not None
            and binding.project in set(getattr(actor, "allowed_projects", ()) or ())
        )
        if allowed:
            self._authorize_project_access(binding.project, action)
        return allowed

    def _runtime_agent(self, agent_ref: str) -> object:
        selected = str(agent_ref).removeprefix("agent://")
        agent = next(
            (row for row in self.hands_provider.list_agents() if row.ref == selected),
            None,
        )
        if agent is None:
            raise RuntimeError(f"Automation Runner Agent is not registered: {selected}")
        return agent

    def _team_target_receipt(self, run_ref: str) -> dict:
        """Verify that construction evidence names a Work lease that finished its Task.

        The target Hand proves the change by completing a Task under a lease;
        ``run_ref`` is that lease as ``task://lease/<id>`` (or the bare id).
        """
        lease_id = str(run_ref or "").strip().removeprefix("task://lease/")
        lease = self.work_lease_repository.get(lease_id) if lease_id.startswith("wl_") else None
        if lease is None or lease.get("state") != "succeeded":
            return {}
        return {
            "ref": f"task://lease/{lease_id}",
            "project": lease["project"], "task_id": lease["task_id"],
            "agent": (lease.get("holder") or {}).get("agent"),
            "completed_at": (lease.get("close") or {}).get("at"),
        }

    def _audit_automation_control(self, event: dict) -> object:
        canonical = json.dumps(event, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        receipt_id = "automation:" + hashlib.sha256(canonical.encode()).hexdigest()[:32]
        return self.audit_api.append({
            "receipt_id": receipt_id,
            "type": "change",
            "timestamp": event["timestamp"],
            "actor": event["actor"],
            "target_refs": [event["target_ref"]],
            "outcome": "applied",
            "evidence_refs": [f"oc-app://automation-control/revision/{event['revision']}"],
        })

    @staticmethod
    def _credential_facts() -> dict:
        """Which credential is calling, so two Agents of one person stay distinct."""

        principal = current_principal()
        if principal is None:
            return {}
        claims = principal.claims if isinstance(principal.claims, dict) else {}
        return {
            "client_id": str(principal.client_id or ""),
            "label": str(claims.get("hand") or principal.client_id or ""),
        }

    @staticmethod
    def _agent_kind_aliases(agent: str) -> frozenset[str]:
        """Every id the adapter catalog gives the same Agent kind."""

        from hands.adapters.catalog import adapters

        for row in adapters():
            identifiers = frozenset({row.id, row.name, *row.aliases})
            if agent in identifiers:
                return identifiers
        return frozenset()

    def _audit_work_lease(self, event: dict) -> object:
        canonical = json.dumps(event, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        receipt_id = "work-lease:" + hashlib.sha256(canonical.encode()).hexdigest()[:32]
        target = (
            f"kanban://{event['project']}/_work/{event['task_id']}"
            if event.get("task_id") else "cockpit://work/dispatch"
        )
        return self.audit_api.append({
            "receipt_id": receipt_id,
            "type": "change",
            "timestamp": event["occurred_at"],
            "actor": event["actor"],
            "target_refs": [target],
            "outcome": "applied",
            "evidence_refs": [f"oc-app://work-lease/{event['action']}"],
        })

    def _audit_message(self, event: dict) -> object:
        canonical = json.dumps(event, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        receipt_id = "message:" + hashlib.sha256(canonical.encode()).hexdigest()[:32]
        return self.audit_api.append_owned(str(event["actor"]), {
            "receipt_id": receipt_id,
            "type": "change",
            "timestamp": event["timestamp"],
            "actor": event["actor"],
            "target_refs": [event["message_ref"]],
            "outcome": event["outcome"],
            "evidence_refs": [event["receipt_ref"]],
        })

    def _audit_account_lifecycle(self, event: dict) -> object:
        observed = {**event, "timestamp": self.clock()}
        canonical = json.dumps(observed, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        receipt_id = "account:" + hashlib.sha256(canonical.encode()).hexdigest()[:32]
        payload = {
            "receipt_id": receipt_id,
            "type": "change",
            "timestamp": observed["timestamp"],
            "actor": event["actor"],
            "target_refs": [f"cockpit://account/{event['target']}"],
            "outcome": "applied",
            "evidence_refs": [
                f"oc-app://account-lifecycle/{event['action']}/{event['revision']}"
            ],
        }
        owner_ref = event.get("owner_ref")
        return (
            self.audit_api.append_owned(str(owner_ref), payload)
            if owner_ref is not None else self.audit_api.append(payload)
        )

    def _audit_automation_attempt_control(self, event: dict) -> object:
        canonical = json.dumps(event, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        receipt_id = "attempt-control:" + hashlib.sha256(canonical.encode()).hexdigest()[:32]
        return self.audit_api.append({
            "receipt_id": receipt_id, "type": "change",
            "timestamp": event["timestamp"], "actor": self.caller().principal_id,
            "target_refs": [f"automation://attempt/{event['attempt_id']}"],
            "outcome": "applied",
            "evidence_refs": [f"oc-app://automation-control/revision/{event['revision']}"],
        })

    def _audit_execution_session_control(self, event: dict) -> object:
        canonical = json.dumps(event, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        receipt_id = "execution-control:" + hashlib.sha256(canonical.encode()).hexdigest()[:32]
        evidence = str(event.get("command_ref") or event["action"])
        return self.audit_api.append({
            "receipt_id": receipt_id, "type": "change",
            "timestamp": event["timestamp"], "actor": event["actor"],
            "target_refs": [event["target_ref"]], "outcome": "applied",
            "evidence_refs": [f"oc-app://execution-control/{event['action']}/{evidence}"],
        })

    def _authorize_tenant_resource(
        self, action: str, resource_type: str = "goal.organization",
    ) -> None:
        if not self._authorization_enforced:
            return
        # Automation is a product-owned workload, not another user Account.
        # Its exact verified identity may only read the managed Team
        # declaration projection; all writes and every other OC resource keep
        # using the normal live Authorization decision below.
        if (
            action == "read"
            and resource_type == "team.declaration-governance-learning-usage"
            and is_automation_team_reader(current_principal())
        ):
            return
        caller = self.caller()
        decision = self.authorization_api.decide(
            caller.principal_id,
            self.tenant_id,
            AccessRequest(
                ResourceScope.tenant(self.tenant_id),
                action,
                resource_type,
            ),
        )
        if not decision.allowed:
            raise PermissionError("tenant_resource_forbidden")

    def _authorize_project_context(self, slug: str, write: bool) -> None:
        self._authorize_project_access(slug, "update" if write else "read")

    def _authorize_project_access(self, slug: str, action: str) -> None:
        if not self._authorization_enforced:
            return
        caller = self.caller()
        decision = self.authorization_api.decide(
            caller.principal_id,
            self.tenant_id,
            AccessRequest(
                ResourceScope.project(self.tenant_id, slug),
                action,
                "project.project",
            ),
        )
        if not decision.allowed:
            raise PermissionError("project_not_found")

    def _authorize_resident_result_ref(self, ref: str) -> None:
        """Resolve a reported result ref through its existing owner read gate."""

        value = str(ref or "").strip()
        if value.startswith("project://"):
            slug = value.removeprefix("project://").split("/", 1)[0]
            self.project_api.get_project(slug)
            return
        if value.startswith("project-intent://"):
            slug = value.removeprefix("project-intent://").split("/", 1)[0]
            self.project_api.get_project(slug)
            return
        if value.startswith("information://event/"):
            self.information_api.get_event(value.removeprefix("information://event/"))
            return
        raise ValueError("Resident Run result_ref is not recognized by an OC owner")

    def _authorize_project_create(self) -> None:
        if not self._authorization_enforced:
            return
        caller = self.caller()
        decision = self.authorization_api.decide(
            caller.principal_id,
            self.tenant_id,
            AccessRequest(
                ResourceScope.tenant(self.tenant_id),
                "create",
                "project.project",
            ),
        )
        if not decision.allowed:
            raise PermissionError("project_create_forbidden")

    def _authorize_project_admin(self, slug: str) -> None:
        if not self._authorization_enforced:
            return
        caller = self.caller()
        decision = self.authorization_api.decide(
            caller.principal_id,
            self.tenant_id,
            AccessRequest(
                ResourceScope.project(self.tenant_id, slug),
                "administer",
                "project.knowledge-promotion",
            ),
        )
        if not decision.allowed:
            raise PermissionError("project_not_found")

    def _visible_project_ids(self) -> set[str]:
        if not self._authorization_enforced:
            return {row.slug for row in self.project_repository.projects()}
        caller = self.caller()
        return set(self.authorization_api.visible_project_ids(
            caller.principal_id, self.tenant_id,
        ))

    def _on_project_created(self, project) -> None:
        if not self._authorization_enforced:
            return
        owner_id = str(project.owner_ref).removeprefix("principal://")
        self.authorization_api.create_project_scope(
            self.tenant_id, project.slug, owner_id, now=self.clock(),
        )

    def _project_context_actor(self, slug: str, write: bool) -> str:
        # Trusted in-process owner policy, backed by live Project membership.
        project = self.project_repository.project(slug)
        self._authorize_project_context(slug, write)
        if write and project.status == "archived":
            raise PermissionError("archived Project context is read-only")
        return self.caller().principal_id

    def _human_caller(self) -> Caller:
        """The caller of a route that no product workload may use."""
        if is_automation_team_reader(current_principal()):
            raise PermissionError("this credential can only read the managed Team")
        return self.caller()

    def caller(self) -> Caller:
        return caller_from_current_principal(
            test_principal=self._test_principal,
            test_allowed_projects=self._test_allowed_projects,
            test_founder=self._test_founder,
            test_permissions=self._test_permissions,
            access_resolver=self.access_resolver if self._authorization_enforced else None,
        )

    @property
    def project_intent_created_by_ref(self) -> str:
        return self.caller().ref

# Compatibility name for focused tests and older bootstrap helpers. It remains
# a plain in-process service graph; only OcApplicationRuntime is a Channel.
OneCreatorChannels = ApplicationServices

__all__ = ["ApplicationServices", "OneCreatorChannels"]

"""Migration composition for OC App application services.

Construction is deliberately cheap: repositories do not open SQLite until a
use case invokes them, so Contexture check/list remain I/O-free.
"""

from __future__ import annotations

from collections.abc import Mapping

from datetime import datetime, timezone
import os
from pathlib import Path
from urllib.parse import urlsplit

from ..modules.project.adapters import (
    ObjectDbKnowledgePromotionRepository, ObjectDbProjectRepository,
)
from ..modules.project.application import (
    ProjectApplication, ProjectKnowledgeActor, ProjectKnowledgeApplication,
)
from ..modules.project.context_storage import ProjectContextStorage
from ..modules.project.adapters.content_storage import ContentProjectContextStorage
from ..modules.project.adapters.resource_search import ProjectResourceSearch
from ..modules.agent import AgentModule, calling_credential, kind_aliases
from ..modules.agent.adapters import ObjectDbReconciliationRepository
from ..modules.account.adapters import users as account_users
from ..modules.account.application import AccountApplication
from ..modules.account.domain import AccountActor
from ..modules.account.adapters import credentials as account_credentials
from ..modules.account.adapters import device_authorizations as account_device_authorizations
from ..modules.account.adapters import session_tokens as account_session_tokens
from ..modules.account.adapters import oauth as account_oauth
from ..modules.account.adapters.sql_store import AccountStore
from ..modules.authorization.adapters import AccountPrincipalDirectory, SqlAuthorizationRepository
from ..modules.authorization.application import AuthorizationService
from ..modules.authorization.domain.capabilities import CAPABILITY_IDS, catalog_projection
from ..modules.authorization.domain.model import AccessRequest, ResourceScope
from ..modules.work.adapters import (
    ContentTaskContextStorage, ObjectDbLeaseRepository,
    ObjectDbWorkStore,
)
from ..modules.work.application import (
    HostingConnections, HostingWake, LeaseMessages, WorkActor, WorkApplication,
    WorkLeaseApplication,
)
from ..modules.work.application.lease_messages import PRODUCER_ID as WORK_DISPATCH_PRODUCER
from ..modules.work.policies import LeaseSettings
from ..modules.team.adapters import ContextureProfileCatalog, SqlDraftRepository
from ..modules.team.application import TeamActor, TeamApplication
from ..modules.team.application.ports import ProfileCatalog
from ..modules.system.plan import PlanAccess
from ..modules.space.adapters import ContentSpaceFolder
from ..modules.space.application import SpaceApplication
from ..platform.file_history import FileHistory
from .space import ProjectSpacePort, WorkSpacePort
from ..modules.system.distribution.adapters import (
    PrebuiltReleaseCatalog, ShellLauncherRenderer,
)
from ..modules.system.distribution.application import DistributionApplication
from ..modules.audit.adapters import ObjectDbReceiptRepository
from ..modules.audit.application import AuditApplication
from ..modules.audit.api import AuditActor
from ..modules.account.adapters.lifecycle_receipts import AccountLifecycleReceipts
from ..modules.work.adapters.lease_receipts import WorkLeaseReceipts
from ..modules.automation.assembly import assemble_automation
from ..capabilities.team import declarations as team_declarations
from ..modules.system.instance.application import InstanceAddress, InstanceUpdate
from .message_integrations import ProjectKnowledgeMessageProjection
from storage.api import content_store_from_env
from .storage import configure_storage
from ..platform.invocation.principal import (
    Caller,
    caller_from_current_principal,
)
from contexture import current_principal
from ..modules.system.health.application import StorageHealthApplication
from .live_access import LiveAccessResolver
from .access_administration import ProjectAccessAdministration, TenantAccessAdministration
from .runtime_profile import selected_runtime_profile



#: The business objects whose changes owners publish (ADR 0173). The composition
#: root registers them; the platform bus itself knows none of them.
RESOURCE_CHANGE_KINDS = frozenset({
    "message", "agent", "work", "project", "space", "team", "account",
    "information", "resident", "automation", "system",
})


def _agent_directory() -> list[dict]:
    """The Agent directory as pages render it; the endpoint is filled in by the page."""

    from hands.adapters.directory import public_directory
    return public_directory("{endpoint}")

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
                 permissions: frozenset[str] | None = None,
                 storage_catalog=None, sql_runtime=None,
                 content_store=None,
                 account_session_secret=None, account_session_ttl=None,
                 tenant_id: str | None = None,
                 authorization_enforced: bool | None = None,
                 team_catalog: ProfileCatalog | None = None) -> None:
        from ..capabilities.action_catalog import ActionCatalog
        self.actions_api = ActionCatalog()
        self.account_session_secret = (account_session_tokens.secret_from_environment()
                                       if account_session_secret is None else account_session_secret)
        self.account_session_ttl = (account_session_tokens.ttl_from_environment()
                                    if account_session_ttl is None else account_session_ttl)
        self._test_principal = principal
        self._test_allowed_projects = tuple(allowed_projects or ())
        self._test_founder = bool(founder)
        self._test_permissions = frozenset(CAPABILITY_IDS if permissions is None else permissions)
        self.tenant_id = str(tenant_id or os.environ.get("OC_TENANT_ID") or "oc").strip()
        self._authorization_enforced = (
            os.environ.get("OC_AUTHORIZATION_ENFORCED") == "1"
            if authorization_enforced is None else bool(authorization_enforced)
        )
        self.clock = clock or (
            lambda: datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        )
        from oc_app.platform.resource_changes import ChangePublisher
        self.resource_changes = ChangePublisher(kinds=RESOURCE_CHANGE_KINDS)
        self.runtime_profile = selected_runtime_profile()
        catalog, self.storage_runtime = configure_storage(
            path=goal_db_path, storage_root=storage_root, catalog=storage_catalog, runtime=sql_runtime,
        )
        self.relational = self.storage_runtime.relational
        self._storage_catalog = catalog
        # The usage ledger (Contexture ADR 026) lives at the layout's oc.usage-ledger.
        from oc_app.platform.usage import configure_usage_ledger
        configure_usage_ledger(catalog.location("oc.usage-ledger").path)
        self.storage_health_api = StorageHealthApplication(catalog)
        if content_store is None:
            content_store = content_store_from_env(storage_root=catalog.instance_root)
        self.content_store = content_store
        task_context = ContentTaskContextStorage(self.content_store)
        self.file_history = FileHistory(self.content_store, clock=self.clock)
        self.project_content_repository = ContentProjectContextStorage(
            self.content_store, history=self.file_history,
        )
        self.project_resource_search = ProjectResourceSearch(self.content_store)

        def context_factory(principal, slug, collection):
            return self.project_content_repository.project_context(
                principal, slug, collection,
            )
        self.project_repository = ObjectDbProjectRepository(factory=self.relational)
        self.project_context_storage = ProjectContextStorage(
            authorize=self._project_context_actor,
            context_factory=context_factory,
            require_content_ready=self.content_store.require_ready,
        )
        self.project_api = ProjectApplication(
            self.project_repository,
            changes=self.resource_changes,
            context_storage=self.project_context_storage,
            resource_search=self.project_resource_search,
            context_authorize=self._authorize_project_context,
            access_authorize=self._authorize_project_access,
            authorize_create=self._authorize_project_create,
            visible_projects=self._visible_project_ids,
            actor_ref=lambda: self.caller().ref,
            on_project_created=self._on_project_created,
        )
        self.space_api = SpaceApplication(
            changes=self.resource_changes,
            folder=ContentSpaceFolder(self.content_store, self.file_history),
            history=self.file_history,
            projects=ProjectSpacePort(self.project_api),
            authorize_admin=self._authorize_space_admin,
            actor=lambda: self.caller().ref,
            clock=self.clock,
            oc_version=os.environ.get("CONTEXTOCTOPUS_RELEASE_VERSION", ""),
        )
        if team_catalog is None:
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
            SqlDraftRepository(factory=self.relational, session=team_session),
            changes=self.resource_changes,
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
        )
        # Project Types are mandatory Team Role contracts. The selected local
        # (or injected managed) catalog is the only resolver authority.
        self.project_api.type_role_resolver = self.team_api.resolve_project_types
        from ..modules.project.application.type_catalog import ProjectTypeCatalog
        self.project_types_api = ProjectTypeCatalog(self.project_api, self.team_api)
        self.work_api = WorkApplication(
            ObjectDbWorkStore(factory=self.relational),
            changes=self.resource_changes,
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
            input_reader=self._read_work_input,
            input_candidates_reader=self._work_input_candidates,
            clock=self.clock,
            access_authorize=self._authorize_work_access,
            credential=calling_credential,
        )
        self.space_api.work = WorkSpacePort(self.work_api)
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
            session_tokens=self.account_store.adapter(account_session_tokens),
            device_authorizations=self.account_store.adapter(account_device_authorizations),
            audit=AccountLifecycleReceipts(
                self.audit_api, caller_ref=lambda: self.caller().ref, clock=lambda: self.clock(),
            ),
            changes=self.resource_changes,
            capability_catalog=catalog_projection,
            oauth_clients=self.account_oauth,
        )
        self.authorization_repository = SqlAuthorizationRepository(factory=self.relational)
        self.authorization_api = AuthorizationService(
            changes=self.resource_changes,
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
        from .sharing import build_account_sharing
        self.sharing_api = build_account_sharing(self, catalog.instance_root)
        from ..platform.change_operations import ChangeOperations
        self.operations_api = ChangeOperations(
            history=self.file_history, tenant_id=self.tenant_id,
            project_api=self.project_api, authorize=self._authorize_change_history,
            clock=self.clock, changes=self.resource_changes,
        )
        self.sharing_api.group_changes = self.operations_api.owner_scope
        self.project_api.record_change = self.operations_api.record_projection
        self.work_api.record_change = self.operations_api.record_projection
        self.work_api.change_batch = self.operations_api.owner_scope
        self.team_api.record_change = self.operations_api.record_projection
        # Builds the Inbox, Delivery (push and Agent wake-ups), Sources (external
        # events) and the Router's store, and subscribes the Agent-change
        # notices. The Router itself is attached once Work exists.
        self.automation = assemble_automation(
            relational=self.relational,
            clock=self.clock,
            caller_id=lambda: self.caller().principal_id,
            caller_founder=lambda: self.caller().founder,
            caller_permissions=lambda: self.caller().permissions,
            principal_exists=self.account_api.principal_exists,
            receipts=self.audit_api,
            changes=self.resource_changes,
            authorize_sources=lambda action: self._authorize_tenant_resource(
                action, "information.connector-event-pipeline",
            ),
        )
        self.automation_repository = self.automation.router_repository
        # HTTP and MCP keep reaching the Inbox and Delivery through these channel names.
        self.message_api = self.automation.inbox
        self.notification_api = self.automation.delivery
        self.information_api = self.automation.sources
        self.idea_top3_message_sink = self.automation.message_sink("idea_factory.daily")
        self.project_knowledge_repository = ObjectDbKnowledgePromotionRepository(factory=self.relational)
        self.project_knowledge_api = ProjectKnowledgeApplication(
            changes=self.resource_changes,
            repository=self.project_knowledge_repository,
            projects=self.project_repository,
            project_context=self.project_context_storage,
            target_metadata_reader=lambda slug, path: self.project_api.read_resource_metadata(
                f"project://{slug}", ref=path,
            ),
            record_curation=self.project_context_storage.record_curation,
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
            messages=ProjectKnowledgeMessageProjection(
                self.automation.message_sink("project.knowledge-promotion"),
            ),
        )
        self.project_api.knowledge = self.project_knowledge_api
        self.reconciliation_repository = ObjectDbReconciliationRepository(factory=self.relational)
        self.agent = AgentModule(
            sessions=self.reconciliation_repository,
            project=self.project_api,
            team=self.team_api,
            credentials=self.account_api,
            clients=self.account_oauth,
            content_store=self.content_store,
            owner_ref=lambda: self.caller().ref,
            owner_id=lambda: self.caller().principal_id,
            clock=self.clock,
            renewal_horizon_seconds=account_oauth.REFRESH_TTL_SECONDS,
            changes=self.resource_changes,
            history=self.file_history,
        )
        # HTTP and MCP keep reaching the Agent module through these channel names.
        self.reconciliation_api = self.agent.sessions
        self.agent_self_api = self.agent.self_description
        self.work_lease_repository = ObjectDbLeaseRepository(factory=self.relational)
        self.work_lease_api = WorkLeaseApplication(
            self.work_api, self.work_lease_repository,
            changes=self.resource_changes,
            actor=lambda: WorkActor(
                principal_id=self.caller().principal_id,
                founder=self.caller().founder,
                allowed_projects=self.caller().allowed_projects,
            ),
            clock=self.clock,
            credential=calling_credential,
            settings=LeaseSettings.from_environment(),
            attention=LeaseMessages(self.automation.message_sink(WORK_DISPATCH_PRODUCER)),
            agent_aliases=kind_aliases,
            project_slugs=lambda: tuple(row.slug for row in self.project_repository.projects()),
            audit=WorkLeaseReceipts(self.audit_api, owner_ref=lambda: self.caller().ref),
            connections=self.agent.roster.authorized_agents,
            hosting=HostingConnections(),
        )
        self.hosting_wake = HostingWake(self.work_lease_api, self.work_lease_api.hosting)
        self.work_api.task_closed = self.work_lease_api.end_task_leases
        self.work_api.task_is_held = lambda task_id: self.work_lease_repository.open_for_task(task_id) is not None
        self.agent.presence = self.work_lease_api
        self.account_api.agent_disconnected = self.agent.disconnected
        from ..modules.automation.router.api import AutomationActor
        # HTTP and MCP keep reaching the Router through this channel name.
        self.automation_api = self.automation.attach_router(
            work=self.work_api,
            leases=self.work_lease_api,
            actor=self._automation_actor(AutomationActor),
            readers={"work": self._recall_task, "project": self._recall_project},
            connections=self.agent.roster.router_candidates,
            changes=self.resource_changes,
            directory=_agent_directory,
        )
        self.plan_api = PlanAccess.from_environment()
        self.instance_address_api = InstanceAddress.from_environment(
            actor=self._human_caller, changes=self.resource_changes,
        )
        self.instance_update_api = InstanceUpdate.from_environment(
            actor=self._human_caller, changes=self.resource_changes,
        )
        # HTTP and MCP keep reaching Reports through this channel name.
        self.resident_api = self.automation.attach_reports(
            relational=self.relational,
            reporter=lambda: self.caller().principal_id,
            project_read=lambda slug: self.project_api.get_project(slug),
            changes=self.resource_changes,
        )
        self.resident_report_repository = self.resident_api.reports
        self.distribution_api = DistributionApplication(
            PrebuiltReleaseCatalog(), ShellLauncherRenderer(),
        )
    def _planning_context_closure(self, project: str, byte_budget: int) -> dict:
        """Discover candidates without loading the Project's entire body tree."""
        from ..modules.work.application.inputs import input_budget
        input_budget(byte_budget)
        return {
            "project": self.project_api.get_project(project),
            "project_resources": self.project_api.context_candidates(f"project://{project}"),
            "selection": "Select relevant references, pin them with work/set-context-bindings, then read work/read-inputs.",
        }

    def _read_work_input(self, binding: dict, byte_budget: int) -> dict:
        """Resolve through each owner using the current caller, never its raw store."""
        from ..modules.work.application.inputs import source_kind, InputSourceFailure
        ref = binding["ref"]
        version = binding.get("version") or {}
        if source_kind(ref) == "method":
            from contexture.core.graph.errors import GraphError
            try:
                return self.team_api.read_method(
                    ref, graph_version=version.get("graph_version"), byte_budget=byte_budget,
                )
            except GraphError as error:
                if error.code == "permission_denied":
                    raise PermissionError("selected method is unavailable to the current caller") from error
                if error.code in {"source_changed", "source_version_unavailable", "profile_scope_invalid"}:
                    reason = "source_unavailable" if error.code == "profile_scope_invalid" else error.code
                    raise InputSourceFailure(reason) from error
                raise
        source = urlsplit(ref)
        if source.scheme == "project":
            return self.project_api.read_resource_version(
                f"project://{source.netloc}", ref=ref,
                expected_etag=version.get("etag"), byte_budget=byte_budget,
            )
        identifier = source.path.strip("/").split("/", 1)[0]
        selected = self.work_api.read_context(
            f"work://task/{identifier}", ref=ref, byte_budget=byte_budget,
        )
        expected = version.get("etag")
        if expected is not None and selected.get("etag") != expected:
            raise RuntimeError("source_version_unavailable")
        return selected

    def _work_input_candidates(self, task: dict, query: str, limit: int) -> dict:
        documents = (
            self.project_api.context_candidates(
                f"project://{task['project']}", query=query, limit=limit,
            ) if task.get("project") else {"candidates": [], "truncated": False}
        )
        return {
            "schema": "oc.work-input-candidates/1", "task_ref": task["ref"],
            "documents": documents,
            "methods": self.team_api.context_candidates(query=query, limit=limit),
        }

    def team_role_impacts(self, *, role_keys: tuple[str, ...], profile_keys: tuple[str, ...],
                          role_nodes: Mapping[str, tuple[str, ...]]) -> dict:
        project = self.project_api.type_role_impacts(role_keys)
        work = self.work_api.role_impacts(
            role_keys=role_keys, profile_keys=profile_keys, role_nodes=role_nodes,
        )
        omissions = [*project["omissions"], *work["omissions"]]
        truncated = project["truncated"] or work["truncated"]
        return {
            "complete": project["complete"] and work["complete"],
            "truncated": truncated, "project_types": project["project_types"],
            "allocations": work["allocations"], "method_inputs": work["method_inputs"],
            "omissions": omissions,
        }

    def _project_exists(self, slug: str) -> bool:
        return self.project_repository.project(str(slug)) is not None

    @staticmethod
    def _credential_facts() -> dict:
        """Which credential is calling, so two Agents of one person stay distinct."""

        principal = current_principal()
        if principal is None:
            return {}
        # Contexture freezes claims as a read-only mapping (mappingproxy), never a
        # dict; reading them as a dict made every Agent look like the person.
        claims = principal.claims if isinstance(principal.claims, Mapping) else {}
        return {
            "client_id": str(principal.client_id or ""),
            "label": str(claims.get("hand") or principal.client_id or ""),
            "kind": str(claims.get("credential_kind") or ""),
        }

    def _automation_actor(self, actor_type):
        """Who calls Automation, and whether through an Agent connection."""

        def resolve():
            facts = self._credential_facts()
            is_agent = str(facts.get("kind") or "") in {"hand", "oauth_mcp"}
            return actor_type(
                principal_id=self.caller().principal_id,
                client_id=str(facts.get("client_id") or "") if is_agent else "",
                label=str(facts.get("label") or "") if is_agent else "",
                kind="agent" if is_agent else "person",
            )
        return resolve

    def _recall_task(self, ref: str, byte_budget: int) -> dict:
        from oc_app.kernel.references import task_id_from_ref
        task = self.work_api.get_task(task_id_from_ref(ref))
        related = [f"project://{task['project']}"] if task.get("project") else []
        related += [f"work://task/{item}" for item in task.get("dependencies") or ()]
        lease = None
        try:
            lease = self.work_lease_api.task_lease(str(task["id"])).get("lease")
        except (KeyError, PermissionError, ValueError):
            pass
        return {"summary": {
            "title": task.get("title"), "status": task.get("status"),
            "description": str(task.get("description") or "")[:byte_budget],
            "execution": (task.get("execution") or {}).get("mode"),
            "holder": ((lease or {}).get("holder") or {}).get("label"),
            "question": ((lease or {}).get("question") or {}).get("text"),
            "last_progress": ((lease or {}).get("last_progress") or {}).get("summary"),
        }, "related": related}

    def _recall_project(self, ref: str, byte_budget: int) -> dict:
        slug = ref.removeprefix("project://").split("/", 1)[0]
        project = self.project_api.get_project(slug)
        return {"summary": {
            "name": project.get("name") or slug, "status": project.get("status"),
            "summary": str(project.get("summary") or project.get("description") or "")[:byte_budget],
        }, "related": []}

    def _authorize_tenant_resource(
        self, action: str, resource_type: str = "goal.organization",
    ) -> None:
        if not self._authorization_enforced:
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

    def _authorize_work_access(self, slug: str | None, action: str) -> None:
        """Work Tasks with a Project use its scope; Tasks without one, the tenant's."""

        if slug is None:
            self._authorize_tenant_resource(action, "work.task")
        else:
            self._authorize_project_access(slug, action)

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

    def _authorize_change_history(self, path: str, action: str) -> None:
        parts = path.split("/")
        if parts[0] == "projects" and len(parts) > 1:
            try:
                self.project_api.get_project(parts[1])
            except (KeyError, FileNotFoundError):
                if action != "write" or len(parts) != 2:
                    raise
                from pydantic import TypeAdapter
                from ..modules.project.domain.entities import Slug
                TypeAdapter(Slug).validate_python(parts[1])
                self._authorize_project_create()
                return
            self._authorize_project_context(parts[1], action == "write")
        elif parts[0] == "work":
            if len(parts) == 1:
                self._authorize_work_access(None, "create" if action == "write" else "read")
            else:
                task = self.work_api.get_task(parts[1])
                self._authorize_work_access(task.get("project"), "update" if action == "write" else "read")
        elif parts[0] == "team":
            self._authorize_tenant_resource(
                "govern" if action == "write" else "read",
                "team.declaration-governance-learning-usage",
            )
        else:
            self._authorize_space_admin()

    def _authorize_space_admin(self) -> None:
        """Whole-space export, import, work records and history: the Founder only."""
        if not self.caller().founder:
            raise PermissionError("space_admin_required")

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
        """The caller of a route that only a person may use."""
        return self.caller()

    def caller(self) -> Caller:
        return caller_from_current_principal(
            test_principal=self._test_principal,
            test_allowed_projects=self._test_allowed_projects,
            test_founder=self._test_founder,
            test_permissions=self._test_permissions,
            access_resolver=self.access_resolver if self._authorization_enforced else None,
        )

# Compatibility name for focused tests and older bootstrap helpers. It remains
# a plain in-process service graph; only OcApplicationRuntime is a Channel.
OneCreatorChannels = ApplicationServices

__all__ = ["ApplicationServices", "OneCreatorChannels"]

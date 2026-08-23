"""Runtime dependencies for oc_app controllers.

Construction is deliberately cheap: repositories do not open SQLite until a
use case invokes them, so Contexture check/list remain I/O-free.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from contexture import Channels

from .domains.goal.infrastructure import ObjectDbGoalRepository
from .domains.project.infrastructure import ObjectDbProjectRepository
from .domains.project_intent.infrastructure import ObjectDbProjectIntentRepository
from .domains.workitem.infrastructure import ObjectDbWorkItemRepository
from .domains.architecture.infrastructure import SystemModelRepository
from .domains.infra.infrastructure import InfraDeclarationRepository
from .domains.team.infrastructure import TeamDeclarationWriter, TeamYamlRepository
from .domains.team import gateway as team_gateway
from .domains.notebook.infrastructure import MarkdownGitNotebook
from .domains.activity.infrastructure import ObjectDbActivityRepository
from .domains.desk.infrastructure import DeskFactory
from .domains.memory.infrastructure import MarkdownMemoryRepository, StorageWorkUnitRepository
from .domains.conversation.infrastructure import ConversationRepository
from storage.api import StorageCatalog
from .policies.principal import Caller, caller_from_current_principal
from .use_cases.work_lifecycle import runtime_ports


class OneCreatorChannels(Channels):
    def __init__(self, *, goal_db_path: str | Path | None = None,
                 activity_db_path: str | Path | None = None, activity_clock=None,
                 storage_root: str | Path | None = None, principal: str | None = None,
                 allowed_projects: tuple[str, ...] | None = None, founder: bool | None = None,
                 memory_project: str | None = None, project_intent_clock=None,
                 team_declaration_writer: TeamDeclarationWriter | None = None,
                 workitem_clock=None, workitem_runtime_ports: dict | None = None,
                 activity_panorama_facts=None) -> None:
        self.goal_repository = ObjectDbGoalRepository(goal_db_path)
        self.project_repository = ObjectDbProjectRepository(goal_db_path)
        self.project_intent_repository = ObjectDbProjectIntentRepository(goal_db_path)
        self.workitem_repository = ObjectDbWorkItemRepository(goal_db_path)
        self.architecture_repository = SystemModelRepository()
        self.infra_repository = InfraDeclarationRepository()
        self.team_repository = TeamYamlRepository()
        # A declaration writer is injected as one complete adapter so the
        # Controller never knows roster/catalog paths or cross-file refresh
        # mechanics. Production uses the writer's established validated paths;
        # tests provide an isolated writer over temporary files.
        self.team_declaration_repository = team_declaration_writer or TeamDeclarationWriter()
        # Team's external capabilities all leave through one gateway, so a
        # third-party credential is custodied there rather than on every hand.
        self.gateway = team_gateway.configured()
        self.notebook_repository = MarkdownGitNotebook()
        self.activity_repository = ObjectDbActivityRepository(activity_db_path or goal_db_path)
        self.activity_clock = activity_clock or (lambda: datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"))
        # Panorama joins Activity observations with host-owned declarations and
        # live placement facts.  Keep that projection at the application edge:
        # the injected port returns ``seats``, ``work``, and ``roles`` rather
        # than leaking Infra/Work/Team adapters into the Activity domain.
        self.activity_panorama_facts = activity_panorama_facts
        self.project_intent_clock = project_intent_clock or self.activity_clock
        self.workitem_clock = workitem_clock or self.activity_clock
        supplied_ports = dict(workitem_runtime_ports or {})
        self.workitem_runtime_ports = {**runtime_ports(self), **supplied_ports}
        # Content authorities remain Storage-owned.  Request identity is read
        # from Contexture at invocation time; these explicit values exist only
        # for isolated controller tests that do not stand up an MCP server.
        catalog = StorageCatalog(storage_root=storage_root)
        self.memory_repository = MarkdownMemoryRepository(catalog)
        self.work_unit_memory_repository = StorageWorkUnitRepository(catalog)
        self.conversation_repository = ConversationRepository()
        self._test_principal = principal
        self._test_allowed_projects = tuple(allowed_projects or ())
        self._test_founder = bool(founder)
        self._test_memory_project = memory_project or ""
        self._storage_catalog = catalog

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

    @property
    def desk_repository(self):
        caller = self.caller()
        location = self._storage_catalog.location("desk.files", principal=caller.principal_id)
        return DeskFactory(location.path).for_principal(caller.principal_id)

    def work_execution_unit_path(self, project: str, unit: str) -> Path:
        """Memory-owned location port consumed by the WorkExecution adapter."""
        return self.work_unit_memory_repository.unit_path(project, unit)

"""Runtime dependencies for oc_app controllers.

Construction is deliberately cheap: repositories do not open SQLite until a
use case invokes them, so Contexture check/list remain I/O-free.
"""

from __future__ import annotations

from datetime import datetime, timezone
import os
from pathlib import Path

from contexture import Channels

from .domains.goal.infrastructure import ObjectDbGoalRepository
from .domains.project.infrastructure import ObjectDbProjectRepository
from .domains.project_intent.infrastructure import ObjectDbProjectIntentRepository
from .domains.workitem.infrastructure import ObjectDbWorkItemRepository
from .domains.architecture.infrastructure import SystemModelRepository
from .domains.infra.infrastructure import InfraDeclarationRepository
from .domains.team.infrastructure import TeamDeclarationWriter, TeamYamlRepository
from .domains.notebook.infrastructure import MarkdownGitNotebook
from .domains.activity.infrastructure import ObjectDbActivityRepository
from .domains.desk.infrastructure import DeskFactory
from .domains.memory.infrastructure import MarkdownMemoryRepository, StorageWorkUnitRepository
from storage.api import StorageCatalog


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
        self.workitem_runtime_ports = dict(workitem_runtime_ports or {})
        # Content authorities remain Storage-owned.  The composition root takes
        # identity/scope as host inputs; environment defaults only make the
        # standalone Contexture CLI inspectable and never widen a caller's
        # authority beyond its configured deployment identity.
        catalog = StorageCatalog(storage_root=storage_root)
        self.memory_repository = MarkdownMemoryRepository(catalog)
        self.work_unit_memory_repository = StorageWorkUnitRepository(catalog)
        self.memory_principal = principal or os.environ.get("OC_PRINCIPAL", "unbound")
        self.project_intent_created_by_ref = (
            self.memory_principal if self.memory_principal.startswith("principal://")
            else "principal://%s" % self.memory_principal)
        self.workitem_created_by_ref = self.project_intent_created_by_ref
        self.memory_allowed_projects = tuple(allowed_projects if allowed_projects is not None else
                                             filter(None, os.environ.get("OC_ALLOWED_PROJECTS", "").split(",")))
        self.memory_founder = bool(founder) if founder is not None else os.environ.get("OC_FOUNDER") == "1"
        self.memory_project = memory_project or os.environ.get("OC_MEMORY_PROJECT", "")
        self.desk_repository = DeskFactory(catalog.instance_root).for_principal(self.memory_principal)

"""Small production composition for the single central Automation Worker."""

from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path

from hands.control.adapters import ObjectDbHandsRepository
from hands.providers.omnigent import configured_hands_provider
from hands.task_sessions import TaskSessionActor, TaskSessionApplication
from hands.task_sessions.repository import TaskSessionRepository
from oc_app.capabilities.team import declarations as team_declarations
from oc_app.modules.project.adapters import (
    ObjectDbProjectRepository, ObjectDbProjectWorkspaceRepository,
)
from oc_app.modules.project.application import ProjectWorkspaceActor, ProjectWorkspaceApplication
from oc_app.modules.team.adapters import ContextureProfileCatalog, JsonDraftRepository
from oc_app.modules.team.application import TeamActor, TeamApplication
from oc_app.modules.work.adapters import KanboardWorkStore, ObjectDbPlanReceiptRepository
from oc_app.modules.work.application import WorkActor, WorkApplication
from oc_app.modules.project.adapters.openviking_resources import OpenVikingTaskContextStorage
from oc_app.modules.account.adapters import users as account_users
from oc_app.modules.account.adapters.sql_store import AccountStore
from oc_app.modules.message import (
    BoundMessageSink, MessageActor, MessageApplication, ObjectDbMessageRepository,
)
from storage.api import StorageCatalog, OpenVikingConfig, OpenVikingStore
from oc_app.bootstrap.storage import configure_storage
from substrate.machines.adapters import MachineDeclarationRepository

from .application import TaskAutomationApplication
from .messages import AutomationMessages
from .control import (
    AutomationControlActor, AutomationControlApplication, AutomationControlRepository,
)
from .repository import AutomationAttemptRepository


def _team_catalog(env=None):
    """Static source catalog, or the served managed Team (decision 1, fail closed)."""
    env = os.environ if env is None else env
    if (env.get("OC_GRAPH_MODE") or "static").strip() == "managed":
        from oc_app.modules.team.adapters.remote_catalog import RemoteProfileCatalog
        return RemoteProfileCatalog(
            env.get("OC_AUTOMATION_TEAM_URL", ""), env.get("OC_AUTOMATION_TEAM_TOKEN", ""),
            hands=team_declarations.hand_descriptors)
    return ContextureProfileCatalog(
        profiles=team_declarations.profile_descriptors,
        hands=team_declarations.hand_descriptors,
        profile_body=team_declarations.profile_body,
        skill_body=team_declarations.skill_body,
    )


def _team(principal: str, factory) -> TeamApplication:
    return TeamApplication(
        _team_catalog(),
        JsonDraftRepository(factory=factory),
        actor=lambda: TeamActor(
            principal_id=principal, founder=True,
            permissions=frozenset({"team.govern", "team.optimize"}),
        ),
        clock=lambda: "automation-runtime",
    )


def _project_workspaces(factory,
                        principal: str) -> ProjectWorkspaceApplication:
    projects = ObjectDbProjectRepository(factory=factory)
    machines = MachineDeclarationRepository()
    policies = AutomationControlRepository(factory=factory)
    project_slugs = lambda: tuple(
        row.project for row in policies.policies() if row.enabled
    )
    host_links = ObjectDbHandsRepository(factory=factory)
    return ProjectWorkspaceApplication(
        ObjectDbProjectWorkspaceRepository(factory=factory),
        actor=lambda: ProjectWorkspaceActor(
            principal_id=principal, founder=True,
            allowed_projects=project_slugs(),
            permissions=frozenset({"runtime.infrastructure"}),
        ),
        project_exists=lambda slug: projects.project(slug) is not None,
        machine_exists=lambda ref: (
            ref in machines.machine_refs() or _machine_delegated(host_links, ref)
        ),
        clock=lambda: datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        runtime_machine_owned=lambda actor, machine: _machine_delegated(
            host_links, machine,
        ),
    )


def _agent(provider: object, agent_ref: str) -> object:
    selected = str(agent_ref).removeprefix("agent://")
    rows = provider.list_agents()  # type: ignore[attr-defined]
    agent = next((row for row in rows if row.ref == selected), None)
    if agent is None:
        raise RuntimeError(f"Automation Runner Agent is not registered: {selected}")
    return agent


def _host_for_machine(repository: ObjectDbHandsRepository, machine_ref: str) -> str:
    rows = repository.host_links_for_machine("omnigent", str(machine_ref))
    owner = os.environ.get("OC_AUTOMATION_RUNTIME_OWNER", "").strip()
    if owner:
        owner_ref = owner if owner.startswith("principal://") else f"principal://{owner}"
        rows = [row for row in rows if row.owner_ref == owner_ref]
    if not rows:
        raise RuntimeError(f"Machine {machine_ref} has no Omnigent Host link")
    if len(rows) != 1:
        raise RuntimeError(
            f"Machine {machine_ref} has ambiguous Omnigent Host links; "
            "configure OC_AUTOMATION_RUNTIME_OWNER"
        )
    return rows[0].provider_host_ref


def _machine_delegated(
    repository: ObjectDbHandsRepository, machine_ref: str,
) -> bool:
    try:
        _host_for_machine(repository, machine_ref)
        return True
    except RuntimeError:
        return False


def build_automation_control_application(
    *, object_db_path: str | Path | None = None,
    principal: str = "automation://prefect",
    provider: object | None = None,
    storage_catalog=None, sql_runtime=None, storage_root=None,
) -> AutomationControlApplication:
    catalog, runtime = configure_storage(path=object_db_path, storage_root=storage_root,
                                         catalog=storage_catalog, runtime=sql_runtime)
    factory = runtime.relational
    projects = ObjectDbProjectRepository(factory=factory)
    policies = AutomationControlRepository(factory=factory)
    machines = MachineDeclarationRepository()
    team = _team(principal, factory)
    workspaces = _project_workspaces(factory, principal)
    host_links = ObjectDbHandsRepository(factory=factory)
    selected_provider = provider or configured_hands_provider()
    return AutomationControlApplication(
        AutomationControlRepository(factory=factory),
        actor=lambda: AutomationControlActor(
            principal_id=principal, founder=True,
            allowed_projects=tuple(
                row.project for row in policies.policies() if row.enabled
            ),
            permissions=frozenset({"automation.manage"}),
        ),
        project_exists=lambda slug: projects.project(slug) is not None,
        team=team, project_workspaces=workspaces,
        machine_exists=lambda ref: (
            ref in machines.machine_refs() or _machine_delegated(host_links, ref)
        ),
        agent_resolver=lambda ref: _agent(selected_provider, ref),
    )


def build_automation_application(*, object_db_path: str | Path | None = None,
                                 principal: str = "automation://prefect",
                                 storage_catalog=None, sql_runtime=None,
                                 storage_root=None, content_store=None) -> TaskAutomationApplication:
    """Build only the authorities needed by the resident Prefect worker."""

    catalog, runtime = configure_storage(path=object_db_path, storage_root=storage_root,
                                         catalog=storage_catalog, runtime=sql_runtime)
    factory = runtime.relational
    projects = ObjectDbProjectRepository(factory=factory)
    team = _team(principal, factory)
    content = content_store if content_store is not None else OpenVikingStore(OpenVikingConfig.from_env())
    policies = AutomationControlRepository(factory=factory)
    # An enabled Project automation policy is the worker's explicit,
    # revocable delegation.  The service principal never receives every
    # Project merely because it runs inside the deployment.
    visible_projects = lambda: tuple(
        row.project for row in policies.policies() if row.enabled
    )
    work = WorkApplication(
        KanboardWorkStore(),
        actor=lambda: WorkActor(
            principal_id=principal, founder=True,
            allowed_projects=visible_projects(),
        ),
        project_lookup=projects.project, team=team,
        project_slugs=visible_projects,
        context_storage=OpenVikingTaskContextStorage(content),
        plan_receipts=ObjectDbPlanReceiptRepository(factory=factory),
        clock=lambda: datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
    )
    provider = configured_hands_provider()
    workspaces = _project_workspaces(factory, principal)
    host_links = ObjectDbHandsRepository(factory=factory)
    sessions = TaskSessionApplication(
        work, provider, TaskSessionRepository(factory=factory),
        actor=lambda: TaskSessionActor(
            principal_id=principal, founder=True,
            allowed_projects=visible_projects(),
            permissions=frozenset({"runtime.workbench"}),
        ),
        workspace_resolver=workspaces.resolve_confirmed,
        host_resolver=lambda machine: _host_for_machine(host_links, machine),
    )
    control = build_automation_control_application(
        object_db_path=object_db_path, principal=principal, provider=provider,
        storage_catalog=catalog, sql_runtime=runtime,
    )
    # Message addressing needs only Account identity truth. Do not couple the
    # worker to Account's optional Project visibility view.
    accounts = AccountStore(factory=factory).adapter(account_users)
    principal_exists = lambda ref: bool(
        ref.startswith("principal://")
        and (row := accounts.get(ref.removeprefix("principal://")))
        and row.get("status") == "active"
    )
    from oc_app.bootstrap.message_integrations import configured_message_recipient_ref
    message_api = MessageApplication(
        ObjectDbMessageRepository(factory=factory),
        actor=lambda: MessageActor(principal),
        clock=lambda: datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        principal_exists=principal_exists,
    )
    messages = AutomationMessages(
        BoundMessageSink(
            message_api, "automation.prefect", configured_message_recipient_ref,
        ),
    )
    return TaskAutomationApplication(
        work, sessions, AutomationAttemptRepository(factory=factory),
        resource_resolver=control.resolve_task_runner,
        workspace_resolver=workspaces.resolve_confirmed,
        host_resolver=lambda machine: _host_for_machine(host_links, machine),
        host_probe=provider.get_host,
        agent_resolver=lambda ref: _agent(provider, ref),
        session_stopper=provider.stop_session,
        messages=messages,
    )


__all__ = ["build_automation_application", "build_automation_control_application"]

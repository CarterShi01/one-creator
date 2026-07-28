"""Scoped Task runtime shared by future MCP and A2A bindings."""

from dataclasses import dataclass
import copy
import os

import _repo
import surface as surface_gate
import task_policy as policy
from task_authorities import AuthoritySnapshot
from task_errors import Conflict, NotAllowed, TaskNotCancelable, TaskNotFound, ValidationError
from task_store import EXTENSION_URI, TERMINAL_STATES, TaskStore


task_api = _repo.task_api()


def _refs(value):
    if value is None:
        return frozenset()
    if isinstance(value, str):
        values = value.split(",")
    else:
        values = value
    return frozenset(str(item).strip() for item in values if str(item).strip())


@dataclass(frozen=True)
class TaskScope:
    principal: str
    role: str
    effective_agent_ref: object
    capabilities: frozenset
    visible_project_refs: frozenset
    writable_project_refs: frozenset
    delegate_agent_refs: frozenset
    coordinator_agent_refs: frozenset
    allowed_backend_refs: frozenset
    allowed_surface_refs: frozenset
    cockpit: bool = False
    effective_hand_ref: object = None

    @classmethod
    def from_identity(cls, principal, role, authority=None, environ=None):
        environment = environ or os.environ
        principal = str(principal or "").strip().lower()
        role = str(role or "").strip().lower()
        configured_agent = str(environment.get("OC_TASK_AGENT_REF") or "").strip() or None
        candidate_agent = configured_agent or ("agent://%s" % role if role else None)
        extra_surfaces = _refs(environment.get("OC_TASK_SURFACE_REFS"))
        authority = authority or AuthoritySnapshot(extra_surfaces)
        if configured_agent and configured_agent not in authority.agents:
            raise ValidationError("OC_TASK_AGENT_REF does not resolve in Team authority")
        effective_agent = candidate_agent if candidate_agent in authority.agents else None
        configured_hand = str(environment.get("OC_TASK_HAND_REF") or "").strip() or None
        if configured_hand:
            if effective_agent is None:
                raise ValidationError("OC_TASK_HAND_REF requires an effective Agent")
            authority.validate_hand_for_agent(configured_hand, effective_agent)
        cockpit = surface_gate.is_cockpit(principal, role)

        all_projects = frozenset(authority.projects)
        configured_projects = _refs(environment.get("OC_TASK_PROJECT_REFS"))
        if configured_projects - all_projects:
            raise ValidationError("OC_TASK_PROJECT_REFS contains unknown projects")
        if cockpit:
            projects = configured_projects or all_projects
        elif configured_projects:
            projects = configured_projects
        elif effective_agent:
            project = (authority.agents.get(effective_agent) or {}).get("project")
            projects = all_projects if project == "*" else (
                frozenset({"project://%s" % project}) if project else frozenset())
        else:
            projects = frozenset()

        capabilities = set()
        if effective_agent:
            capabilities.update((authority.agents.get(effective_agent) or {}).get("task_capabilities") or [])
        if cockpit:
            capabilities.update({policy.DELEGATE, policy.ORCHESTRATE})

        declared_delegates = frozenset(
            (authority.agents.get(effective_agent) or {}).get("delegate_agent_refs") or [])
        if cockpit:
            declared_delegates = frozenset(authority.agents)
        configured_delegates = _refs(environment.get("OC_TASK_DELEGATE_AGENT_REFS"))
        if configured_delegates - declared_delegates:
            raise ValidationError("OC_TASK_DELEGATE_AGENT_REFS exceeds Team authority")
        delegate_agents = configured_delegates or declared_delegates
        declared_coordinators = frozenset(authority.coordinators) \
            if (cockpit or policy.ORCHESTRATE in capabilities) else frozenset()
        configured_coordinators = _refs(environment.get("OC_TASK_COORDINATOR_AGENT_REFS"))
        if configured_coordinators - declared_coordinators:
            raise ValidationError("OC_TASK_COORDINATOR_AGENT_REFS exceeds Team authority")
        coordinators = configured_coordinators or declared_coordinators
        # P4 ships direct Tasks only. An Infra declaration does not make an adapter executable.
        # P6 must explicitly enable each implemented backend ref.
        backends = _refs(environment.get("OC_TASK_ENABLED_BACKEND_REFS"))
        if backends - frozenset(authority.backends):
            raise ValidationError("OC_TASK_ENABLED_BACKEND_REFS contains unknown backends")

        return cls(
            principal=principal,
            role=role,
            effective_agent_ref=effective_agent,
            capabilities=frozenset(capabilities),
            visible_project_refs=projects,
            writable_project_refs=projects,
            delegate_agent_refs=delegate_agents,
            coordinator_agent_refs=coordinators,
            allowed_backend_refs=backends,
            allowed_surface_refs=frozenset(authority.surfaces) | extra_surfaces,
            cockpit=cockpit,
            effective_hand_ref=configured_hand,
        )


class TaskRuntime:
    def __init__(self, scope, store=None, authority=None, backend_adapters=None):
        self.scope = scope
        self._store = store
        self.authority = authority or AuthoritySnapshot(
            scope.allowed_surface_refs,
        )
        self.backend_adapters = (self._default_backend_adapters()
                     if backend_adapters is None else backend_adapters)

    def _default_backend_adapters(self):
        adapters = {}
        if ("infra://hermes-kanban" in self.authority.backends
            and "infra://hermes-kanban" in self.scope.allowed_backend_refs):
            from hermes_backend import HermesTaskBackend

            def board_resolver(project_ref):
                project = self.authority.projects[project_ref]
                return project.get("board") or project_ref[len("project://"):]

            adapters["infra://hermes-kanban"] = HermesTaskBackend(
                board_resolver=board_resolver,
                assignee=os.environ.get("OC_HERMES_TASK_ASSIGNEE", "cto"))
        return adapters

    @property
    def store(self):
        if self._store is None:
            self._store = TaskStore()
        return self._store

    @classmethod
    def from_identity(cls, principal, role, store=None, authority=None, environ=None):
        environment = environ or os.environ
        authority = authority or AuthoritySnapshot(_refs(environment.get("OC_TASK_SURFACE_REFS")))
        scope = TaskScope.from_identity(principal, role, authority, environ)
        return cls(scope, store, authority)

    def _can_read(self, task):
        extension = (task.get("metadata") or {}).get(EXTENSION_URI) or {}
        creator = extension.get("createdByRef")
        principal_ref = self.scope.principal if "://" in self.scope.principal else (
            "principal://%s" % self.scope.principal)
        can_read_project = self.scope.cockpit or policy.ORCHESTRATE in self.scope.capabilities
        return (
            (can_read_project and extension.get("projectRef") in self.scope.visible_project_refs)
            or (self.scope.effective_agent_ref is not None
                and extension.get("assignedAgentRef") == self.scope.effective_agent_ref)
            or creator in {principal_ref, self.scope.effective_agent_ref}
        )

    def _visible(self, task):
        if not self._can_read(task):
            raise TaskNotFound("Task not found")
        return task

    def send(self, message, request_extension, task_extension=None, context_id=None,
             reference_task_ids=None):
        request_extension = copy.deepcopy(request_extension or {"tracking": "auto"})
        try:
            task_api.validate_extension("sendMessageRequestMetadata", request_extension)
        except Exception as error:
            if isinstance(error, ValidationError):
                raise
            raise ValidationError("invalid SendMessage request extension: %s" % error) from error

        candidate_message = copy.deepcopy(message or {})
        if context_id is not None:
            if candidate_message.get("contextId") not in (None, context_id):
                raise ValidationError("Message contextId does not match context_id")
            candidate_message["contextId"] = context_id
        if reference_task_ids is not None:
            refs = list(reference_task_ids)
            if candidate_message.get("referenceTaskIds") not in (None, refs):
                raise ValidationError("Message referenceTaskIds do not match request")
            candidate_message["referenceTaskIds"] = refs
        message_errors = task_api.validate_core_document("Message", candidate_message)
        if message_errors:
            raise ValidationError("invalid A2A Message: %s" % "; ".join(message_errors))
        for reference_id in candidate_message.get("referenceTaskIds") or []:
            self._visible(self.store.get(reference_id))

        if request_extension["tracking"] == "auto" and task_extension is None:
            return {"kind": "message", "tracked": False, "message": candidate_message}
        if task_extension is None:
            raise ValidationError("tracking=required needs Task metadata")

        extension = copy.deepcopy(task_extension)
        execution = extension.get("execution") or {}
        control_mode = request_extension.get("executionMode")
        target = request_extension.get("targetAgentRef")
        if control_mode is not None and execution.get("mode") != control_mode:
            raise ValidationError("request executionMode does not match Task metadata")
        if target is not None and extension.get("assignedAgentRef") != target:
            raise ValidationError("request targetAgentRef does not match assignedAgentRef")

        metadata = {EXTENSION_URI: extension}
        self.authority.validate_task_metadata(metadata, EXTENSION_URI)
        try:
            task_api.validate_extension("taskMetadata", extension)
        except task_api.ExtensionValidationError as error:
            raise ValidationError("invalid Task metadata: %s" % error) from error
        policy.authorize_create(
            self.scope.capabilities,
            self.scope.principal,
            self.scope.effective_agent_ref,
            metadata,
            EXTENSION_URI,
            self.scope.writable_project_refs,
            self.scope.delegate_agent_refs,
            self.scope.coordinator_agent_refs,
            self.scope.allowed_backend_refs,
            self.scope.allowed_surface_refs,
        )
        backend_ref = (extension.get("execution") or {}).get("backendRef")
        if backend_ref is not None and backend_ref not in self.backend_adapters:
            raise NotAllowed("Task backend adapter is not available")
        for dependency_ref in extension.get("dependencyTaskRefs") or []:
            self._visible(self.store.get(dependency_ref[len("task://"):]))
        task = self.store.create(self.scope.principal, candidate_message, metadata, context_id)
        if backend_ref is not None:
            task = self.backend_adapters[backend_ref].bind(self.store, task["id"])["task"]
        return {"kind": "task", "tracked": True, "task": task}

    def get(self, task_id, history_length=0, include_artifacts=False):
        task = self._visible(self.store.get(task_id, history_length, include_artifacts))
        backend_ref = ((task.get("metadata") or {}).get(EXTENSION_URI) or {}).get("execution", {}).get(
            "backendRef")
        adapter = self.backend_adapters.get(backend_ref)
        if adapter is not None:
            try:
                if backend_ref in self.scope.allowed_backend_refs:
                    adapter.bind(self.store, task_id)
                else:
                    adapter.sync(self.store, task_id)
                task = self.store.get(task_id, history_length, include_artifacts)
            except Conflict:  # another sync won the CAS; local Task truth remains readable
                pass
        return self._visible(task)

    def list(self, context_id=None, state=None, page_size=50, page_token=None, updated_after=None):
        if self.scope.cockpit:
            return self.store.list(
                context_id=context_id, state=state, project_refs=self.scope.visible_project_refs,
                page_size=page_size, page_token=page_token, updated_after=updated_after)
        if not self.scope.effective_agent_ref:
            return {"tasks": [], "nextPageToken": "", "pageSize": int(page_size), "totalSize": 0}
        return self.store.list(
            context_id=context_id, state=state, assigned_agent_ref=self.scope.effective_agent_ref,
            project_refs=self.scope.visible_project_refs or None,
            page_size=page_size, page_token=page_token, updated_after=updated_after)

    def cancel(self, task_id, reason=None, expected_revision=None):
        task = self._visible(self.store.get(task_id))
        if task["status"]["state"] in TERMINAL_STATES:
            raise TaskNotCancelable("terminal Task cannot be canceled")
        extension = task["metadata"][EXTENSION_URI]
        allowed = self.scope.cockpit or extension.get("assignedAgentRef") == self.scope.effective_agent_ref
        if not allowed:
            raise TaskNotFound("Task not found")
        backend_ref = extension.get("execution", {}).get("backendRef")
        adapter = self.backend_adapters.get(backend_ref)
        if backend_ref is not None:
            if adapter is None or backend_ref not in self.scope.allowed_backend_refs:
                raise NotAllowed("Task backend adapter is not available")
            result = adapter.cancel(self.store, task_id, reason, expected_revision)
            updated_task = result["task"] if "task" in result else result
            return {"task": updated_task, "revision": updated_task["revision"]}
        return self.store.cancel(task_id, self.scope.effective_agent_ref or self.scope.principal,
                                 reason, expected_revision)

    def _executor_task(self, task_id):
        if not self.scope.effective_agent_ref:
            raise TaskNotFound("Task not found")
        task = self.store.get(task_id)
        policy.authorize_executor(task["metadata"], EXTENSION_URI, self.scope.effective_agent_ref)
        if (task["metadata"][EXTENSION_URI].get("execution") or {}).get("backendRef") is not None:
            raise NotAllowed("backend Tasks are executed through their native adapter")
        return task

    def sync_backend(self, task_id):
        task = self.get(task_id)
        backend_ref = (task["metadata"][EXTENSION_URI].get("execution") or {}).get("backendRef")
        adapter = self.backend_adapters.get(backend_ref)
        if adapter is None or backend_ref not in self.scope.allowed_backend_refs:
            raise NotAllowed("Task backend adapter is not available")
        return adapter.sync(self.store, task_id)

    def legacy_tasks(self):
        if not self.scope.cockpit:
            raise NotAllowed("legacy Task projection is cockpit-only")
        adapter = self.backend_adapters.get("infra://hermes-kanban")
        if adapter is None:
            return []
        tasks = []
        for project_ref in sorted(self.scope.visible_project_refs):
            project = self.authority.projects.get(project_ref)
            if not project:
                continue
            board = project.get("board") or project_ref[len("project://"):]
            tasks.extend(adapter.legacy_tasks(board, project_ref))
        return tasks

    def claim(self, task_id, hand_ref, expected_revision):
        task = self._executor_task(task_id)
        hand_ref = str(hand_ref or "").strip()
        if not self.scope.effective_hand_ref:
            raise NotAllowed("Task executor has no configured Hand instance")
        if hand_ref != self.scope.effective_hand_ref:
            raise NotAllowed("handRef does not match the executor process")
        self.authority.validate_hand_for_agent(hand_ref, self.scope.effective_agent_ref)
        extension = task["metadata"][EXTENSION_URI]
        surface_ref = self.authority.hand_surface(hand_ref, extension["projectRef"])
        return self.store.claim(
            task_id, self.scope.effective_agent_ref, hand_ref, surface_ref, expected_revision)

    def report(self, task_id, attempt_id, lease_token, expected_revision,
               expected_attempt_revision, state=None, message=None):
        self._executor_task(task_id)
        if message is None:
            return self.store.heartbeat(
                task_id, attempt_id, lease_token, expected_revision, expected_attempt_revision)
        if state is None:
            raise ValidationError("state is required when report includes a Message")
        return self.store.report(
            task_id, attempt_id, lease_token, expected_revision,
            expected_attempt_revision, state, message)

    def artifact(self, task_id, attempt_id, lease_token, expected_revision,
                 expected_attempt_revision, artifact):
        self._executor_task(task_id)
        return self.store.add_artifact(
            task_id, attempt_id, lease_token, expected_revision,
            expected_attempt_revision, artifact)

    def complete(self, task_id, attempt_id, lease_token, expected_revision,
                 expected_attempt_revision, state="TASK_STATE_COMPLETED", text=None):
        self._executor_task(task_id)
        return self.store.complete(
            task_id, attempt_id, lease_token, expected_revision,
            expected_attempt_revision, state, text)

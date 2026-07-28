"""Fail-closed Task capability policy independent of storage and transport."""

from task_errors import NotAllowed, TaskNotFound, ValidationError


CREATE_SELF = "task:create-self"
DELEGATE = "task:delegate"
ORCHESTRATE = "task:orchestrate"


def _extension(metadata, extension_uri):
    try:
        extension = metadata[extension_uri]
    except (KeyError, TypeError) as error:
        raise ValidationError("Task metadata extension is required") from error
    if not isinstance(extension, dict):
        raise ValidationError("Task metadata extension must be an object")
    return extension


def authorize_create(capabilities, principal, effective_agent_ref, metadata, extension_uri,
                     writable_project_refs, delegate_agent_refs=(), coordinator_agent_refs=(),
                     allowed_backend_refs=(), allowed_surface_refs=()):
    """Authorize one create mode without maintaining a second identity registry."""
    capabilities = frozenset(capabilities or ())
    extension = _extension(metadata, extension_uri)
    execution = extension.get("execution") or {}
    mode = execution.get("mode")
    assigned = extension.get("assignedAgentRef")
    coordinator = extension.get("coordinatorRef")
    dependencies = extension.get("dependencyTaskRefs") or []
    backend = execution.get("backendRef")
    native_refs = execution.get("nativeRefs") or []
    surface = execution.get("surfaceRef")
    project = extension.get("projectRef")
    created_by = extension.get("createdByRef")

    principal_ref = principal if "://" in str(principal) else "principal://%s" % principal
    expected_creator = effective_agent_ref if str(created_by).startswith("agent://") else principal_ref
    if created_by != expected_creator:
        raise NotAllowed("createdByRef must identify the effective caller")

    if project not in frozenset(writable_project_refs or ()):
        raise NotAllowed("principal cannot create Tasks in this project")
    if native_refs:
        raise NotAllowed("clients cannot predeclare backend native refs")
    if surface and surface not in frozenset(allowed_surface_refs or ()):
        raise NotAllowed("Task surface is outside the caller scope")

    if mode == "self":
        if CREATE_SELF not in capabilities:
            raise NotAllowed("task:create-self capability is required")
        if not effective_agent_ref or assigned != effective_agent_ref:
            raise NotAllowed("create-self must assign the effective Agent")
        if dependencies or coordinator is not None or backend is not None:
            raise NotAllowed("create-self cannot add dependencies, coordinator, or backend")
        return "create-self"

    if mode == "delegated":
        if DELEGATE not in capabilities:
            raise NotAllowed("task:delegate capability is required")
        if assigned == effective_agent_ref:
            raise NotAllowed("self-assignment must use execution.mode=self")
        if assigned not in frozenset(delegate_agent_refs or ()):
            raise NotAllowed("target Agent is outside the delegation allow-list")
        if dependencies or coordinator is not None or backend is not None:
            raise NotAllowed("delegate cannot add dependencies, coordinator, or backend")
        return "delegate"

    if mode == "orchestrated":
        if ORCHESTRATE not in capabilities:
            raise NotAllowed("task:orchestrate capability is required")
        allowed_agents = frozenset(delegate_agent_refs or ()) | frozenset({effective_agent_ref})
        if assigned not in allowed_agents:
            raise NotAllowed("assigned Agent is outside the orchestration allow-list")
        if coordinator is not None and coordinator not in frozenset(coordinator_agent_refs or ()):
            raise NotAllowed("coordinator is outside the orchestration allow-list")
        if backend is not None and backend not in frozenset(allowed_backend_refs or ()):
            raise NotAllowed("Task backend is outside the caller scope")
        return "orchestrate"

    raise ValidationError("execution.mode is not supported")


def authorize_read(metadata, extension_uri, visible_project_refs):
    """Hide existence and authorization behind the same not-found result."""
    extension = _extension(metadata, extension_uri)
    if extension.get("projectRef") not in frozenset(visible_project_refs or ()):
        raise TaskNotFound("Task not found")
    return True


def authorize_executor(metadata, extension_uri, effective_agent_ref):
    extension = _extension(metadata, extension_uri)
    if extension.get("assignedAgentRef") != effective_agent_ref:
        raise TaskNotFound("Task not found")
    return True


def authorize_coordinator(metadata, extension_uri, effective_agent_ref):
    extension = _extension(metadata, extension_uri)
    if extension.get("coordinatorRef") != effective_agent_ref:
        raise TaskNotFound("Task not found")
    return True

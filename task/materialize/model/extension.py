"""Strict validation for the versioned OC Task metadata extension."""

import json
import os


HERE = os.path.dirname(os.path.abspath(__file__))
TASK_DIR = os.path.dirname(os.path.dirname(HERE))
SCHEMA_PATH = os.path.join(TASK_DIR, "core", "oc-task-extension.schema.json")
EXTENSION_URI = "https://oc.enjoyapier.cloud/extensions/task/v1"
MAX_EXTENSION_BYTES = 32768

_DEFINITION_BY_LOCATION = {
    "sendMessageRequestMetadata": "sendMessageRequestMetadata",
    "taskMetadata": "taskMetadata",
    "statusMessageMetadata": "statusMessageMetadata",
}
_ALLOWED_PATHS = {
    "SendMessageRequest": {
        ("metadata", EXTENSION_URI): "sendMessageRequestMetadata",
    },
    "Task": {
        ("metadata", EXTENSION_URI): "taskMetadata",
        ("status", "message", "metadata", EXTENSION_URI): "statusMessageMetadata",
    },
    "TaskStatusMessage": {
        ("metadata", EXTENSION_URI): "statusMessageMetadata",
    },
}


class ExtensionValidationError(ValueError):
    pass


def load_extension_schema(path=None):
    with open(path or SCHEMA_PATH, encoding="utf-8") as stream:
        return json.load(stream)


def validate_extension(location, payload, schema=None):
    if location not in _DEFINITION_BY_LOCATION:
        raise ExtensionValidationError("unknown extension location: %s" % location)
    if not isinstance(payload, dict):
        raise ExtensionValidationError("extension payload must be an object")
    encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(encoded) > MAX_EXTENSION_BYTES:
        raise ExtensionValidationError("extension payload exceeds %d bytes" % MAX_EXTENSION_BYTES)
    try:
        import jsonschema
    except ImportError as error:
        raise ExtensionValidationError("jsonschema is required for extension validation") from error
    schema = schema or load_extension_schema()
    definition = _DEFINITION_BY_LOCATION[location]
    root = {
        "$schema": schema["$schema"],
        "$defs": schema["$defs"],
        "$ref": "#/$defs/%s" % definition,
    }
    errors = sorted(jsonschema.Draft202012Validator(root).iter_errors(payload), key=lambda item: list(item.path))
    if errors:
        details = []
        for error in errors:
            path = ".".join(str(part) for part in error.path) or "<root>"
            details.append("%s: %s" % (path, error.message))
        raise ExtensionValidationError("; ".join(details))
    return payload


def _find_extension_paths(value, path=()):
    found = []
    if isinstance(value, dict):
        for key, child in value.items():
            child_path = path + (key,)
            if key == EXTENSION_URI:
                found.append((child_path, child))
            found.extend(_find_extension_paths(child, child_path))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            found.extend(_find_extension_paths(child, path + (index,)))
    return found


def validate_extension_placement(envelope_kind, document):
    if envelope_kind not in _ALLOWED_PATHS:
        raise ExtensionValidationError("unknown envelope kind: %s" % envelope_kind)
    allowed = _ALLOWED_PATHS[envelope_kind]
    payloads = {}
    for path, payload in _find_extension_paths(document):
        location = allowed.get(path)
        if not location:
            raise ExtensionValidationError(
                "%s extension is at invalid path %s" % (envelope_kind, ".".join(str(part) for part in path))
            )
        payloads[location] = validate_extension(location, payload)
    return payloads


def validate_dependency_graph(graph):
    """Reject dependency cycles without treating context membership as exclusivity."""
    if not isinstance(graph, dict):
        raise ExtensionValidationError("dependency graph must be an object")
    visiting = set()
    visited = set()

    def visit(task_ref, trail):
        if task_ref in visiting:
            start = trail.index(task_ref)
            cycle = trail[start:] + [task_ref]
            raise ExtensionValidationError("dependency cycle: %s" % " -> ".join(cycle))
        if task_ref in visited:
            return
        visiting.add(task_ref)
        for dependency in graph.get(task_ref, []):
            if not isinstance(dependency, str):
                raise ExtensionValidationError("dependency refs must be strings")
            visit(dependency, trail + [task_ref])
        visiting.remove(task_ref)
        visited.add(task_ref)

    for task_ref in graph:
        if not isinstance(task_ref, str):
            raise ExtensionValidationError("task refs must be strings")
        visit(task_ref, [])
    return graph


def validate_task_document(document, dependency_graph=None, core_validator=None):
    """Validate one Task through the complete P1 contract boundary."""
    if core_validator is None:
        from .a2a_contract import validate_core_document

        core_validator = validate_core_document
    errors = list(core_validator("Task", document))
    try:
        payloads = validate_extension_placement("Task", document)
    except ExtensionValidationError as error:
        errors.append("Task extension: %s" % error)
        return errors

    metadata = payloads.get("taskMetadata") or {}
    dependencies = list(metadata.get("dependencyTaskRefs") or [])
    task_id = document.get("id") if isinstance(document, dict) else None
    task_ref = "task://%s" % task_id if task_id else None
    if task_ref and task_ref in dependencies:
        errors.append("Task cannot depend on itself")
    if dependency_graph is not None:
        graph = {key: list(value) for key, value in dependency_graph.items()}
        if task_ref:
            graph[task_ref] = dependencies
        try:
            validate_dependency_graph(graph)
        except ExtensionValidationError as error:
            errors.append(str(error))
    return errors

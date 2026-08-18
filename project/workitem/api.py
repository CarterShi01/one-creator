"""Public read and validation boundary for the WorkItem business contract.

This module owns no WorkItem instances and has no runtime side effects. Instance
storage is authoritative in the central Object DB. Card/DAG authority lives in
the Work Unit's Backlog markdown; execution runtime remains separately scoped
and never becomes WorkItem business truth.
"""

import json
import os
import re

import yaml

from project.workitem.model import (artifact_index_ref_for_work_unit, board_ref_for_work_unit,
                            work_unit_ref)


HERE = os.path.dirname(os.path.abspath(__file__))
CORE = os.path.join(HERE, "core")

_MANIFEST_SCHEMA = "workitem.schema.json"
_ARTIFACT_SCHEMA = "artifact-index.schema.json"
_LABELS = "labels.yaml"
_DOCUMENTS = "documents.yaml"
_WORKITEM_ID = re.compile(r"^wi_[a-z0-9](?:[a-z0-9._-]{0,126}[a-z0-9])?$")
_ARTIFACT_ID = re.compile(r"^[a-z0-9](?:[a-z0-9._-]{0,126}[a-z0-9])?$")
_WORKITEM_REF = re.compile(
    r"^workitem://([a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?)/"
    r"(wi_[a-z0-9](?:[a-z0-9._-]{0,126}[a-z0-9])?)$")


class WorkItemContractError(ValueError):
    pass


class SchemaValidatorMissing(RuntimeError):
    """Missing `jsonschema` is an environment failure, not an invalid document.

    Raised rather than returned as one more validation error: conflated, a read
    path reads "validator not installed" as "document invalid" and degrades
    silently, so content vanishes with no error at all, while the write path
    fails loudly on the very same missing package. jsonschema is a hard
    dependency of this module, not an optional extra.
    """


# ── Contract-artifact cache ─────────────────────────────────────────────────
#
# validation_errors() is called once per manifest, and each call would otherwise
# build the manifest schema twice and re-parse labels.yaml once. Measured, that
# re-parse was 86% of a single validation, for a result identical across every
# manifest.
#
# Invalidation is by mtime and size, not "valid while the process lives": the
# declaration layer is hand-written and appliers change it at runtime, so a cache
# that never invalidates would validate against a stale labels.yaml — drift that
# raises no error and silently applies the wrong standard.
_FILE_CACHE = {}


def _stat_key(path):
    try:
        info = os.stat(path)
        return (info.st_mtime_ns, info.st_size)
    except OSError:
        return None


def _load_cached(path, parse):
    stamp = _stat_key(path)
    hit = _FILE_CACHE.get(path)
    if hit is not None and hit[0] == stamp:
        return hit[1]
    with open(path, encoding="utf-8") as stream:
        value = parse(stream)
    _FILE_CACHE[path] = (stamp, value)
    return value


def clear_contract_cache():
    """Clear the cache, for tests and for taking declaration edits into effect at once."""
    _FILE_CACHE.clear()
    _VALIDATORS.clear()


def _load_json(filename, core_dir=None):
    return _load_cached(os.path.join(core_dir or CORE, filename), json.load)


def _load_yaml(filename, core_dir=None):
    return _load_cached(os.path.join(core_dir or CORE, filename),
                        lambda stream: yaml.safe_load(stream) or {})


def manifest_schema(core_dir=None):
    return _load_json(_MANIFEST_SCHEMA, core_dir)


def artifact_index_schema(core_dir=None):
    return _load_json(_ARTIFACT_SCHEMA, core_dir)


def labels(core_dir=None):
    return _load_yaml(_LABELS, core_dir)


def document_registry(core_dir=None):
    """Return the WorkItem-owned Work Unit document declaration."""
    return _load_yaml(_DOCUMENTS, core_dir)


def documents(core_dir=None):
    return tuple(dict(item) for item in document_registry(core_dir).get("documents") or ())


def document_kinds(core_dir=None):
    return tuple(sorted({item["id"] for item in documents(core_dir) if item.get("id")}))


def required_document_paths(core_dir=None):
    """Relative Work Unit paths required before work can be opened or accepted."""
    return tuple(item["path"] for item in documents(core_dir)
                 if item.get("required") and item.get("path"))


def harvest_destinations(core_dir=None):
    return tuple(sorted(item["token"] for item in
                        document_registry(core_dir).get("harvest_destinations") or ()
                        if item.get("token")))


def long_term_destinations(core_dir=None):
    return tuple(sorted(item["token"] for item in
                        document_registry(core_dir).get("harvest_destinations") or ()
                        if item.get("token") and item.get("long_term")))


def closeout_contract_errors(core_dir=None):
    """Validate the owner declarations needed to close and harvest a WorkItem.

    This replaces the old carrier-wide orphan gate. WorkItem termination only
    needs to prove that each required document has a concrete path/template and
    that the harvest vocabulary has both durable and explicit no-op outcomes.
    """
    errors = []
    rows = documents(core_dir)
    seen = set()
    base = os.path.abspath(core_dir or CORE)
    workitem_root = os.path.dirname(base)
    for index, item in enumerate(rows):
        key = (item.get("id"), item.get("path"), tuple(item.get("report_kinds") or ()))
        if key in seen:
            errors.append("duplicate document declaration: %r" % (key,))
        seen.add(key)
        if item.get("required") and not item.get("path"):
            errors.append("required document %r has no Work Unit path" % item.get("id"))
        template = item.get("template")
        if not template:
            errors.append("document %r has no template" % item.get("id"))
        elif not os.path.isfile(os.path.join(workitem_root, str(template))):
            errors.append("document %r template does not exist: %s"
                          % (item.get("id"), template))
    destinations = set(harvest_destinations(core_dir))
    if not destinations:
        errors.append("harvest destination closed set is empty")
    if "none" not in destinations:
        errors.append("harvest destinations require explicit 'none'")
    durable = set(long_term_destinations(core_dir))
    if not durable or not durable <= destinations:
        errors.append("long-term harvest destinations must be a non-empty subset")
    return errors


def workitem_id_pattern():
    """The owner boundary for validating an unqualified WorkItem id."""
    return _WORKITEM_ID


def artifact_id_pattern():
    """The owner boundary for validating an Artifact id."""
    return _ARTIFACT_ID


def label_dimensions(core_dir=None):
    return {name: dict(value) for name, value in (labels(core_dir).get("dimensions") or {}).items()}


def workitem_ref(project_ref, workitem_id):
    project = str(project_ref or "")
    if not project.startswith("project://") or not _WORKITEM_ID.fullmatch(str(workitem_id or "")):
        raise ValueError("invalid Project or WorkItem id")
    return "workitem://%s/%s" % (project[len("project://"):], workitem_id)


def parse_workitem_ref(value):
    match = _WORKITEM_REF.fullmatch(str(value or ""))
    if not match:
        raise ValueError("invalid WorkItem ref")
    return "project://%s" % match.group(1), match.group(2)


# Validator cache, keyed by label plus the schema file's mtime and size, so
# editing the file changes the key and no stale validator is reused.
_VALIDATORS = {}


def _schema_errors(document, schema, label, core_dir=None, filename=None):
    try:
        import jsonschema
    except ImportError as exc:  # environment failure: raise, never disguise as a validation error
        raise SchemaValidatorMissing(
            "jsonschema is required for WorkItem validation "
            "(hard dependency; `pip install jsonschema`)") from exc
    key = (label, _stat_key(os.path.join(core_dir or CORE, filename)) if filename else None)
    validator = _VALIDATORS.get(key)
    if validator is None:
        validator = jsonschema.Draft202012Validator(
            schema, format_checker=jsonschema.Draft202012Validator.FORMAT_CHECKER)
        _VALIDATORS[key] = validator
    errors = []
    for error in sorted(validator.iter_errors(document), key=lambda item: list(item.path)):
        location = ".".join(str(part) for part in error.path) or "<root>"
        errors.append("%s schema %s: %s" % (label, location, error.message))
    return errors


def _registry_errors(core_dir=None):
    errors = []
    schema = manifest_schema(core_dir)
    dimensions = label_dimensions(core_dir)
    properties = schema.get("$defs", {}).get("labels", {}).get("properties", {})
    expected = {"kind", "intent", "source", "impact", "urgency", "risk", "horizon", "tags"}
    if set(dimensions) != expected:
        errors.append("labels registry dimensions must be exactly %s" % sorted(expected))
        return errors
    for name, dimension in dimensions.items():
        prop = properties.get(name) or {}
        if dimension.get("closed"):
            if prop.get("enum") != dimension.get("values"):
                errors.append("label dimension '%s' values drift from manifest schema" % name)
        elif name == "tags" and prop.get("maxItems") != dimension.get("max_items"):
            errors.append("label dimension 'tags' max_items drifts from manifest schema")
    return errors


_LEDGER_TARGETS = {
    "success": "success_criteria",
    "constraint": "constraints",
    "premise": ("ask", "premises"),
    "not_this": ("ask", "not_this"),
}


def _concern_list(document, target):
    """Resolve a ledger `ref` prefix to the concern array it points at."""
    if isinstance(target, tuple):
        outer, inner = target
        return ((document.get(outer) or {}) if isinstance(document.get(outer), dict) else {}).get(inner) or []
    return document.get(target) or []


def _ledger_errors(document):
    """Cross-field rules for the concern ledger.

    The schema pins each row's shape; what it cannot express is that a row must
    be anchored to something the person actually wrote. An unanchored row is the
    failure this ledger exists to prevent: a summary about what the agent did
    instead of what the person cared about.
    """
    errors = []
    ask = document.get("ask")
    if isinstance(ask, dict):
        restated = sorted(set(ask.get("not_this") or []) & set(document.get("success_criteria") or []))
        if restated:
            # The cheapest way to fake a counter-example is to restate the positive one.
            # This catches exactly that shape with zero false positives.
            errors.append("ask.not_this must not restate success_criteria: %s" % restated)
    for position, entry in enumerate(document.get("ledger") or []):
        if not isinstance(entry, dict):
            continue
        ref = str(entry.get("ref") or "")
        verdict = entry.get("verdict")
        label = "ledger[%d]" % position
        if verdict == "new" and ref != "new":
            errors.append("%s verdict 'new' requires ref 'new'" % label)
        elif ref == "new" and verdict != "new":
            errors.append("%s ref 'new' requires verdict 'new'" % label)
        elif ref != "new":
            prefix, _, index = ref.partition(":")
            target = _LEDGER_TARGETS.get(prefix)
            if target is None:
                errors.append("%s unknown ledger ref prefix: %s" % (label, prefix))
            elif not (index.isdigit() and int(index) < len(_concern_list(document, target))):
                errors.append("%s ledger ref out of range: %s" % (label, ref))
        if entry.get("acked") and verdict != "broken":
            errors.append("%s only broken ledger entries can be acked" % label)
    return errors


def validation_errors(document, *, project_refs=None, goal_refs=None, role_refs=None,
                      hand_refs=None, workflow_refs=None, core_dir=None):
    """Validate a WorkItem manifest, including optional authority foreign keys."""
    errors = _schema_errors(document, manifest_schema(core_dir), "workitem",
                            core_dir, _MANIFEST_SCHEMA)
    errors.extend(_registry_errors(core_dir))
    if errors or not isinstance(document, dict):
        return errors
    errors.extend(_ledger_errors(document))

    project_ref = document.get("project_ref")
    if project_refs is not None and project_ref not in set(project_refs):
        errors.append("unknown project_ref: %s" % project_ref)
    for ref in document.get("goal_refs") or []:
        if goal_refs is not None and ref not in set(goal_refs):
            errors.append("unknown goal_ref: %s" % ref)

    policy = document.get("execution_policy") or {}
    required_roles = set(policy.get("required_role_refs") or [])
    allowed_roles = set(policy.get("allowed_role_refs") or [])
    coordinator = policy.get("coordinator_role_ref")
    all_roles = required_roles | allowed_roles | ({coordinator} if coordinator else set())
    if role_refs is not None:
        for ref in sorted(all_roles - set(role_refs)):
            errors.append("unknown role_ref: %s" % ref)
    if allowed_roles and not required_roles <= allowed_roles:
        errors.append("required_role_refs must be a subset of allowed_role_refs when an allow-list exists")
    if coordinator and allowed_roles and coordinator not in allowed_roles:
        errors.append("coordinator_role_ref must belong to allowed_role_refs when an allow-list exists")

    preferred_hands = set(policy.get("preferred_hand_refs") or [])
    allowed_hands = set(policy.get("allowed_hand_refs") or [])
    if hand_refs is not None:
        for ref in sorted((preferred_hands | allowed_hands) - set(hand_refs)):
            errors.append("unknown hand_ref: %s" % ref)
    if allowed_hands and not preferred_hands <= allowed_hands:
        errors.append("preferred_hand_refs must be a subset of allowed_hand_refs when an allow-list exists")

    context = document.get("context") or {}
    try:
        unit_ref = work_unit_ref(context)
    except (TypeError, ValueError) as error:
        unit_ref = ""
        errors.append("invalid WorkItem ContextConfig: %s" % error)
    project_slug = str(project_ref or "").replace("project://", "", 1)
    expected_work_prefix = "work://%s/" % project_slug
    if project_ref and not unit_ref.startswith(expected_work_prefix):
        errors.append("work-unit source must belong to project_ref")
    expected_unit_prefix = "%s%s-" % (expected_work_prefix, document.get("id") or "")
    if document.get("id") and not unit_ref.startswith(expected_unit_prefix):
        errors.append("work-unit source must name a unit owned by this WorkItem id")
    artifact_index_ref = document.get("artifact_index_ref") or ""
    expected_index = (artifact_index_ref_for_work_unit(unit_ref) if unit_ref else None)
    if artifact_index_ref and artifact_index_ref != expected_index:
        errors.append("artifact_index_ref must be artifact-index.yaml in the same Work Unit")
    if ".." in artifact_index_ref.split("/"):
        errors.append("artifact_index_ref must not contain path traversal")

    workflow_ref = policy.get("workflow_ref")
    if workflow_ref and workflow_refs is not None and workflow_ref not in set(workflow_refs):
        errors.append("unknown workflow_ref: %s" % workflow_ref)

    runtime = document.get("runtime") or {}
    board_ref = runtime.get("board_ref")
    root_ref = runtime.get("root_card_ref")
    binding = runtime.get("binding_state")
    last_error = runtime.get("last_error")
    expected_board = board_ref_for_work_unit(unit_ref)
    if board_ref != expected_board:
        errors.append("runtime.board_ref must use the same project/unit as the Work Unit")
    if root_ref and not root_ref.startswith(str(board_ref or "") + "/"):
        errors.append("runtime.root_card_ref must belong to runtime.board_ref")
    if binding == "pending" and root_ref is not None:
        errors.append("pending WorkItem must not have runtime.root_card_ref")
    if binding == "bound" and root_ref is None:
        errors.append("bound WorkItem requires runtime.root_card_ref")
    if binding == "bound" and last_error is not None:
        errors.append("bound WorkItem must not retain runtime.last_error")
    if binding == "failed" and not last_error:
        errors.append("failed WorkItem requires runtime.last_error")
    if document.get("status") == "accepted":
        if binding != "bound":
            errors.append("accepted WorkItem requires a bound root Card")
        if not document.get("artifact_index_ref"):
            errors.append("accepted WorkItem requires artifact_index_ref")
    return errors


def artifact_index_errors(document, core_dir=None):
    errors = _schema_errors(document, artifact_index_schema(core_dir), "artifact-index",
                            core_dir, _ARTIFACT_SCHEMA)
    if errors or not isinstance(document, dict):
        return errors
    ids = [item.get("artifact_id") for item in document.get("artifacts") or []]
    duplicates = sorted({value for value in ids if value and ids.count(value) > 1})
    if duplicates:
        errors.append("duplicate artifact_id values: %s" % duplicates)
    return errors


def validate(document, **kwargs):
    errors = validation_errors(document, **kwargs)
    if errors:
        raise WorkItemContractError("; ".join(errors))
    return document

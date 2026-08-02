"""Public read and validation boundary for the WorkItem business contract.

This module owns no WorkItem instances and has no runtime side effects. Instance
storage lives under ``$HERMES_HOME/projects/<project>/workitems``; Task/DAG/Run
state remains authoritative in Hermes Kanban.
"""

import json
import os
import re

import yaml


HERE = os.path.dirname(os.path.abspath(__file__))
CORE = os.path.join(HERE, "core")

_MANIFEST_SCHEMA = "workitem.schema.json"
_ARTIFACT_SCHEMA = "artifact-index.schema.json"
_LABELS = "labels.yaml"
_WORKITEM_ID = re.compile(r"^wi_[a-z0-9](?:[a-z0-9._-]{0,126}[a-z0-9])?$")
_WORKITEM_REF = re.compile(
    r"^workitem://([a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?)/"
    r"(wi_[a-z0-9](?:[a-z0-9._-]{0,126}[a-z0-9])?)$")


class WorkItemContractError(ValueError):
    pass


def _load_json(filename, core_dir=None):
    with open(os.path.join(core_dir or CORE, filename), encoding="utf-8") as stream:
        return json.load(stream)


def _load_yaml(filename, core_dir=None):
    with open(os.path.join(core_dir or CORE, filename), encoding="utf-8") as stream:
        return yaml.safe_load(stream) or {}


def manifest_schema(core_dir=None):
    return _load_json(_MANIFEST_SCHEMA, core_dir)


def artifact_index_schema(core_dir=None):
    return _load_json(_ARTIFACT_SCHEMA, core_dir)


def labels(core_dir=None):
    return _load_yaml(_LABELS, core_dir)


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


def _schema_errors(document, schema, label):
    try:
        import jsonschema
    except ImportError:
        return ["jsonschema is required for WorkItem validation"]
    validator = jsonschema.Draft202012Validator(
        schema, format_checker=jsonschema.Draft202012Validator.FORMAT_CHECKER)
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


def validation_errors(document, *, project_refs=None, goal_refs=None, role_refs=None,
                      hand_refs=None, workflow_refs=None, board_refs_by_project=None, core_dir=None):
    """Validate a WorkItem manifest, including optional authority foreign keys."""
    errors = _schema_errors(document, manifest_schema(core_dir), "workitem")
    errors.extend(_registry_errors(core_dir))
    if errors or not isinstance(document, dict):
        return errors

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

    context_ref = ((document.get("context") or {}).get("root_ref") or "")
    expected_repo_prefix = "repo://%s/" % str(project_ref or "").replace("project://", "", 1)
    if project_ref and not context_ref.startswith(expected_repo_prefix):
        errors.append("context.root_ref must belong to project_ref")
    if ".." in context_ref.split("/"):
        errors.append("context.root_ref must not contain path traversal")
    artifact_index_ref = document.get("artifact_index_ref") or ""
    if artifact_index_ref and not artifact_index_ref.startswith(expected_repo_prefix):
        errors.append("artifact_index_ref must belong to project_ref")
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
    if board_refs_by_project is not None:
        expected_board = board_refs_by_project.get(project_ref)
        # 板有**两种**合法归属(ADR 0087 修订):
        #   ① 自己的板 `kanban://<wi_id>` —— 新建 WorkItem 的常态,一个活一块板;
        #   ② 项目板 —— 存量记录。Hermes **没有跨板搬卡的原语**,所以老 WorkItem 的
        #      root card 永远留在项目板上,混合模式是**永久**的、不是过渡期。
        # 因此这里必须是集合成员判断,不能是等式 —— 写成等式会让存量 WorkItem
        # 在每一次 update/accept/cancel 上校验失败,即**整体冻死**。
        own_board = "kanban://%s" % document.get("id")
        allowed = {own_board} | ({expected_board} if expected_board else set())
        if board_ref not in allowed:
            errors.append("runtime.board_ref must be the WorkItem's own board or the Project board")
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
    errors = _schema_errors(document, artifact_index_schema(core_dir), "artifact-index")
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

"""Public read and validation boundary for the WorkItem business contract.

This module owns no WorkItem instances and has no runtime side effects. Instance
storage is authoritative in ``$HERMES_HOME/oc.db`` (ADR 0097, ``workitem`` table);
``$HERMES_HOME/projects/<project>/workitems/*.yaml`` is a write-time export, not the
source of truth (still the layout WorkItemStore's callers see via ``list()``/``get()``
— it just no longer reads the file to answer them). Task/DAG/Run state remains
authoritative in Hermes Kanban.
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


class SchemaValidatorMissing(RuntimeError):
    """`jsonschema` 缺席 —— 这是**环境故障**,不是文档非法。

    刻意 raise 而不是当成一条校验错误返回:两者混在一起时,读路径会把
    「校验器没装」读成「文档非法」而**静默降级**。实测(2026-08-09)
    `app/context_reader.py` 的 artifact 分支正是如此 —— 缺包时它走
    `_not_found(ref)`,内容凭空消失、不报任何错;而写路径同一个缺包却
    大声失败。同一个环境故障两种表现,读那种更坏,因为没人会发现。

    ⚠️ `jsonschema` 是本模块的**硬依赖**,不是可选增强。见 `brain-mcp/requirements.txt`。
    """


# ── 契约件缓存(ADR 0097 W2)────────────────────────────────────────────────
#
# 为什么必须缓存:`validation_errors()` 每调一次就
#   · `manifest_schema()` 两次(自己一次 + `_registry_errors()` 一次)
#   · `labels()` 一次(经 `label_dimensions()`)
# 而它是**按 manifest 逐条**调的。实测单条校验 3.93 ms,其中 **3.38 ms(86%)**
# 是重新 yaml 解析 `labels.yaml` —— 而这三份文件对 500 条 manifest 的结果**完全相同**。
#
# 失效判据是 **mtime + size**,不是"进程活着就一直用":声明层是人写的、会在运行期被
# `appliers` 改,缓存住不失效就会出现"改了 labels.yaml 但校验还按旧的走"——
# 那种漂移不报错,只是悄悄用错标准。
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
    """清缓存 —— 给测试与"改完声明层立刻生效"的场景用。"""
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


# validator 缓存。键 = (label, schema 文件的 mtime/size) —— 文件一改就自然换键,
# 不会用陈的;`clear_contract_cache()` 一并清掉。
_VALIDATORS = {}


def _schema_errors(document, schema, label, core_dir=None, filename=None):
    try:
        import jsonschema
    except ImportError as exc:  # 环境故障 → 硬红,不伪装成一条校验错误(见类 docstring)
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
    """Cross-field rules for the concern ledger (ADR 0095 §5.1).

    The schema already pins each row's shape; what it cannot express is that a row must be
    **anchored to something the human actually wrote**. An unanchored row is the failure mode
    this ledger exists to prevent: a summary that talks about what the agent did instead of
    what the person cared about.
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
                      hand_refs=None, workflow_refs=None, board_refs_by_project=None, core_dir=None):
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
    context_ref = context.get("root_ref") or ""
    project_slug = str(project_ref or "").replace("project://", "", 1)
    expected_repo_prefix = "repo://%s/" % project_slug
    # ADR 0096:`work://` 是现行形态(手侧),`repo://` 保留给迁移前的存量 —— 两者都必须属于本项目。
    expected_work_prefix = "work://%s/" % project_slug
    if project_ref and not context_ref.startswith((expected_repo_prefix, expected_work_prefix)):
        errors.append("context.root_ref must belong to project_ref")
    if ".." in context_ref.split("/"):
        errors.append("context.root_ref must not contain path traversal")
    artifact_index_ref = document.get("artifact_index_ref") or ""
    # ★ storage-convergence M2b:与四行之上的 `context.root_ref` 对齐,收 `work://` 与 `repo://` 两种。
    #
    #   改造前这里**只收 `repo://`**,而同一个函数、同一次 ADR 0096 迁移、相隔四行的
    #   `context.root_ref` 已经收了 `work://`。配合 `create-workitem-context.py` 的 `DOCS`
    #   从不生成 artifact-index、以及下面 `status == "accepted"` 强制要求本字段,
    #   后果是 **post-0096 建的 WorkItem 走不完关单** —— 那正是 ADR 0096 §6
    #   "收割还没跑过一次真实关单"的根因,不只是时间没到。
    #
    #   两种前缀都收,是因为存量与新建在 M2 迁移窗口内会并存;迁完后 `repo://` 只剩兼容位。
    if artifact_index_ref and not artifact_index_ref.startswith(
            (expected_repo_prefix, expected_work_prefix)):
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
        #   ① 自己的板 —— 新建 WorkItem 的常态,一个活一块板;
        #   ② 项目板 —— 存量记录,或 Context 已迁到 `work://` 但 root card 仍留在
        #      项目板上的混合态。Hermes **没有跨板搬卡的原语**,所以老 WorkItem 的
        #      root card 永远留在项目板上,混合模式是**永久**的、不是过渡期。
        # 因此这里必须是集合成员判断,不能是等式 —— 写成等式会让存量 WorkItem
        # 在每一次 update/accept/cancel 上校验失败,即**整体冻死**。
        #
        # ⚠️ 2026-08-11 订正(ADR 0112 收尾复查发现,第三处独立犯同一个错的地方——
        # `workitem/manager.py::_reject_unknown_refs` 与 `workitem.schema.json` 已先
        # 修过):「自己的板」原来独立拼 `kanban://<id>`(单段,Hermes 板名的形状)。
        # 板**就是** WorkItem 自己的 Context 单元(ADR 0110 §4-3),所以不该独立算,
        # 该直接从 `context.root_ref` 派生(只换 scheme,路径逐字相同)——两个 ref
        # 天生该是同一个答案,算两次就会算出两个。
        #
        # ★ 这条今天在生产里是**死代码路径**(唯一带真实 `board_refs_by_project` 调用
        # 这个函数的生产调用点 `WorkItemService._validate` 从未被谁调用过——`create()`
        # 删于 G8,这个校验帮手一起该删没删),但 `workitem/workitem-ops/
        # validate_workitems.py` 与手工审计仍在直调它,错的判据不该留着等它被接回去。
        root_ref_ctx = str((document.get("context") or {}).get("root_ref") or "")
        own_board = ("kanban://" + root_ref_ctx[len("work://"):]
                    if root_ref_ctx.startswith("work://") else None)
        allowed = ({own_board} if own_board else set()) | (
            {expected_board} if expected_board else set())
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

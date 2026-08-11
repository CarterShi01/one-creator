#!/usr/bin/env python3
"""workflow.py — OC 声明式工作流定义层(ADR 0019,native-aligned)。

一份 `workflows/*.yaml` = 可保存、可复用的【角色 × 步骤顺序 × 依赖边 × 触发】模板。
本脚本先创建业务 WorkItem/root Card，再经 Hermes 原生 decomposition 物化 Cards/task_links；
之后由原生 dispatcher 单写者执行，Workflow 不持运行状态。

骑原生执行/追踪/路由底座(ADR 0019 修正版):
    - 步骤顺序 = 原生 `parents`(task_links)，root 是整图完成/接受锚;
    - workflow 身份只写原生 `workflow_template_id` / `current_step_key` 追溯列;
  - 不引擎、不新表、不调度器;就绪/gating/spawn 全归原生(别造第二个调度器)。

子命令(裸 argv):
  workflow.py validate [<yaml>|--all]          校验(role∈roster / skills∈已声明 / 无环 / 占位符∈inputs);漂移即非零退出
  workflow.py show <yaml> [--set k=v ...]       干跑预览:渲染后的拓扑+每卡 prompt+将得状态(不写 board)
    workflow.py instantiate <yaml> [opts]         创建 WorkItem 并物化 root graph;opts 见下
  workflow.py list                              列出 workflows/ 下所有模板

instantiate opts:
    --project-ref <ref> WorkItem 归属 Project(默认读模板 project_ref);其声明决定 Hermes board
    --board <slug>      兼容断言；若给出，必须与 Project board 一致
  --set k=v           覆盖 inputs[k](可多次)
    --run-id <id>       实例幂等键(省略则每次新建;同号重跑不重复建卡)
  --dry               只打印将建的卡,不写 board(= show 的别名)
"""
import hashlib
import json
import os
import re
import sys
import uuid

try:
    import yaml
except ImportError:
    sys.exit("需要 pyyaml:pip install pyyaml(或在带 yaml 的环境跑)")

# ── 路径锚 ────────────────────────────────────────────────────────────────
SCRIPTS = os.path.dirname(os.path.abspath(__file__))     # workflows/scripts
WORKFLOWS_DIR = os.path.dirname(SCRIPTS)                 # workflows(本功能域根:模板 + SCHEMA)
ROOT = os.path.dirname(WORKFLOWS_DIR)                    # repo root
ROSTER_YAML = os.path.join(ROOT, "team", "core", "roster.yaml")  # 外键引用 team 域真相源

# ADR 0033:kanban_db 经 brain-mcp 反腐层 hermes_native(全 OC 唯一 import 站点;它自管 vendor path)。
_BRAIN = os.path.join(ROOT, "brain-mcp")
if _BRAIN not in sys.path:
    sys.path.insert(0, _BRAIN)
# brain-mcp 语义重构后 hermes_native 挪进 brain-mcp/native/:先 import _paths 触发 sys.path-flat 引导,
# 否则反腐层依赖的扁平模块会 ModuleNotFoundError。
try:
    import _paths  # noqa: F401
except ImportError:
    pass

PLACEHOLDER = re.compile(r"\{\{\s*([^}\s]+)\s*\}\}")  # 任意非空白非}的 token 即占位符(中文/typo 也要被 flag)
WORKFLOW_NAME = re.compile(r"^[a-z0-9](?:[a-z0-9._-]{0,126}[a-z0-9])?$")
PROJECT_REF = re.compile(r"^project://[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$")
GATE_KINDS = {"human"}
WORKSPACE_KINDS = {"scratch", "worktree"}


# ── 读取层 ────────────────────────────────────────────────────────────────
def _load_yaml(path):
    if not os.path.isfile(path):
        sys.exit(f"❌ 文件不存在:{path}")
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def load_roster():
    """→ (roles:set[str], skills:set[str]) ;skills=全 roster 已声明能力的并集。
    ADR 0034 v2:经 roster_resolver.role_view 派生(skills 由 selector 压平,含组级继承)。"""
    sys.path.insert(0, os.path.join(ROOT, "team"))   # ADR 0055:走 materialize 公共门
    from materialize import api  # noqa: E402
    rres = api.resolver
    d = _load_yaml(ROSTER_YAML)
    roles, skills = set(), set()
    for r in d.get("roles", []) or []:
        v = rres.role_view(r, d)
        roles.add(v["name"])
        skills.update(v["skills"])
    return roles, skills


def load_project_refs():
    """Return the active Project enum through the current citizen-model API.

    ``project_refs()`` belonged to the removed ``project/materialize/api.py``
    facade.  Project became a citizen model in ADR 0103/0106; the live closed
    set now comes from ``Project.refs()`` and deliberately excludes paused or
    archived projects.
    """
    import _repo
    return set(_repo.project_api().Project.refs())


def list_workflows():
    if not os.path.isdir(WORKFLOWS_DIR):
        return []
    return sorted(
        os.path.join(WORKFLOWS_DIR, f)
        for f in os.listdir(WORKFLOWS_DIR)
        if f.endswith((".yaml", ".yml"))
    )


# ── 渲染层({{inputs}}) ───────────────────────────────────────────────────
def _render(text, inputs):
    """把 {{key}} 替换为 inputs[key];list 值用『、』连接,标量转 str。
    返回 (渲染后文本, 引用到的 key 集合)。未知 key 不在这里报错(留给 validate)。"""
    if not isinstance(text, str):
        return text, set()
    used = set()

    def sub(m):
        k = m.group(1)
        used.add(k)
        v = inputs.get(k, m.group(0))  # 缺失保留原样,由 validate 兜
        if isinstance(v, (list, tuple)):
            return "、".join(str(x) for x in v)
        return str(v)

    return PLACEHOLDER.sub(sub, text), used


def _referenced_keys(text):
    return set(PLACEHOLDER.findall(text)) if isinstance(text, str) else set()


# ── 拓扑 ──────────────────────────────────────────────────────────────────
def topo_sort(tasks):
    """Kahn 拓扑排序;返回任务 dict 的有序列表。有环 → 抛 ValueError(带环上节点)。"""
    by_id = {t["id"]: t for t in tasks}
    indeg = {t["id"]: 0 for t in tasks}
    children = {t["id"]: [] for t in tasks}
    for t in tasks:
        for p in t.get("parents", []) or []:
            if p in by_id:
                indeg[t["id"]] += 1
                children[p].append(t["id"])
    queue = [tid for tid, d in indeg.items() if d == 0]
    order = []
    while queue:
        tid = queue.pop(0)
        order.append(by_id[tid])
        for c in children[tid]:
            indeg[c] -= 1
            if indeg[c] == 0:
                queue.append(c)
    if len(order) != len(tasks):
        stuck = sorted(tid for tid, d in indeg.items() if d > 0)
        raise ValueError(f"依赖图有环,涉及节点:{stuck}")
    return order


# ── 校验(一致性不变式:漂移即非零退出,对齐 adr/scripts/validate-adr.py)──────
def validate_workflow(wf, roles, skills, *, project_refs=None, path=""):
    """返回 (errors:list[str], warnings:list[str])。"""
    errs, warns = [], []
    tag = f"[{os.path.basename(path)}] " if path else ""

    name = wf.get("name")
    if not name:
        errs.append(f"{tag}缺顶层 name")
    elif not WORKFLOW_NAME.fullmatch(str(name)):
        errs.append(f"{tag}name 必须是 WorkItem-compatible workflow slug")
    if "version" not in wf:
        errs.append(f"{tag}缺顶层 version")
    project_ref = wf.get("project_ref")
    if not PROJECT_REF.fullmatch(str(project_ref or "")):
        errs.append(f"{tag}project_ref 必须是 project://<slug>")
    elif project_refs is not None and project_ref not in set(project_refs):
        errs.append(f"{tag}project_ref『{project_ref}』不在 Project 声明层(漂移)")
    coordinator = wf.get("coordinator_role") or "cto"
    if coordinator not in roles:
        errs.append(f"{tag}coordinator_role『{coordinator}』不在 roster(漂移)")
    if name and path:
        stem = os.path.splitext(os.path.basename(path))[0]
        if name != stem:
            warns.append(f"{tag}name『{name}』≠ 文件名『{stem}』(建议一致,便于检索)")

    tasks = wf.get("tasks")
    if not isinstance(tasks, list) or not tasks:
        errs.append(f"{tag}tasks 必须是非空列表")
        return errs, warns

    # 节点基本字段 + id 唯一
    ids = []
    for i, t in enumerate(tasks):
        where = f"{tag}tasks[{i}]"
        tid = t.get("id")
        if not tid:
            errs.append(f"{where} 缺 id")
            continue
        ids.append(tid)
        for req in ("role", "prompt"):
            if not t.get(req):
                errs.append(f"{where}({tid}) 缺 {req}")
        role = t.get("role")
        if role and role not in roles:
            errs.append(f"{where}({tid}) role『{role}』不在 roster(漂移)")
        for s in t.get("skills", []) or []:
            if s not in skills:
                errs.append(f"{where}({tid}) skill『{s}』不在已声明能力(漂移)")
        g = t.get("gate")
        if g is not None and g not in GATE_KINDS:
            errs.append(f"{where}({tid}) gate『{g}』非法(只支持:{sorted(GATE_KINDS)})")
        ws = t.get("workspace")
        if ws is not None and ws not in WORKSPACE_KINDS:
            errs.append(f"{where}({tid}) workspace『{ws}』非法(只支持:{sorted(WORKSPACE_KINDS)})")
    dups = sorted({x for x in ids if ids.count(x) > 1})
    if dups:
        errs.append(f"{tag}重复的 task id:{dups}")
    idset = set(ids)

    # parents 指向存在 + 无环
    for t in tasks:
        for p in t.get("parents", []) or []:
            if p not in idset:
                errs.append(f"{tag}{t.get('id')} 的 parent『{p}』不存在")
    if not errs:  # 有缺 id / 悬空 parent 时跳过拓扑(否则误报)
        try:
            topo_sort(tasks)
        except ValueError as e:
            errs.append(f"{tag}{e}")

    # 占位符 ⊆ inputs(漂移:prompt 引用了未声明的 input)
    inputs = wf.get("inputs", {}) or {}
    for t in tasks:
        for field in ("prompt", "title"):
            for k in _referenced_keys(t.get(field, "")):
                if k not in inputs:
                    errs.append(f"{tag}{t.get('id')}.{field} 引用了未声明的 input『{{{{{k}}}}}』")

    # 软提示:角色平时不带该 skill(非漂移,只提醒)
    rolemap = {}
    for r in (_load_yaml(ROSTER_YAML).get("roles", []) or []):
        rolemap[r["name"]] = set(r.get("skills", []) or [])
    for t in tasks:
        role, have = t.get("role"), rolemap.get(t.get("role"), set())
        for s in t.get("skills", []) or []:
            if role in rolemap and s not in have:
                warns.append(f"{tag}{t.get('id')}:角色『{role}』平时不带 skill『{s}』(实例化时会强加载,确认有意)")

    return errs, warns


# ── 实例化 ────────────────────────────────────────────────────────────────
def _request_uuid(name, run_id):
    if run_id is None:
        return str(uuid.uuid4())
    try:
        return str(uuid.UUID(str(run_id)))
    except (ValueError, TypeError, AttributeError):
        return str(uuid.uuid5(uuid.NAMESPACE_URL, "oc-workflow:%s:%s" % (name, run_id)))


def _workitem_draft(wf, project_ref, inputs):
    name = wf["name"]
    roles = sorted({task["role"] for task in wf["tasks"]})
    coordinator = wf.get("coordinator_role") or "cto"
    role_refs = sorted({"agent://%s" % role for role in roles + [coordinator]})
    digest = hashlib.sha256(
        json.dumps(inputs, ensure_ascii=False, sort_keys=True,
                   separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    criteria = list(wf.get("success_criteria") or [
        "All template Cards complete and the coordinator verifies the overall result",
    ])
    constraints = list(wf.get("constraints") or []) + [
        "Workflow template: %s v%s" % (name, wf.get("version", 1)),
        "Workflow input digest: sha256:%s" % digest,
    ]
    return {
        "title": (wf.get("title") or "Workflow: %s" % name)[:160],
        "objective": wf.get("description") or "Complete workflow %s" % name,
        "project_ref": project_ref,
        "goal_refs": list(wf.get("goal_refs") or []),
        "success_criteria": criteria,
        "constraints": constraints,
        "labels": {
            "kind": "automation", "intent": "operate", "source": "workflow",
            "impact": "low", "urgency": "normal", "risk": "low",
            "horizon": "this-cycle",
            "tags": ["workflow"] + ([name] if len(name) <= 64 else []),
        },
        "execution_policy": {
            "coordinator_role_ref": "agent://%s" % coordinator,
            "required_role_refs": ["agent://%s" % role for role in roles],
            "allowed_role_refs": role_refs,
            "preferred_hand_refs": [], "allowed_hand_refs": [],
            "workflow_ref": "workflow://%s" % name,
        },
    }


def _task_brief(manifest, workitem_ref, item):
    criteria = "\n".join("- " + value for value in manifest["success_criteria"])
    constraints = "\n".join("- " + value for value in manifest["constraints"])
    return (
        "WorkItem: %s\nCurrent Task: %s\nRole: agent://%s\n\n"
        "Relevant success criteria:\n%s\n\nConstraints:\n%s\n\n"
        "Context refs:\n- %s\n\nExpected output and validation:\n%s"
        % (workitem_ref, item["title"], item["role"], criteria, constraints,
           manifest["context"]["root_ref"], item["body"])
    )


def instantiate(wf, *, board=None, project_ref=None, overrides=None, run_id=None,
                dry=False, workitems=None, graph_writer=None):
    """Create one WorkItem and instantiate the template into its native root graph."""
    name = wf["name"]
    version = wf.get("version", 1)
    inputs = dict(wf.get("inputs", {}) or {})
    unknown_inputs = sorted(set(overrides or {}) - set(inputs))
    if unknown_inputs:
        raise ValueError("unknown workflow inputs: %s" % unknown_inputs)
    inputs.update(overrides or {})
    request_id = _request_uuid(name, run_id)
    defaults = wf.get("defaults", {}) or {}
    default_ws = defaults.get("workspace", "scratch")

    ordered = topo_sort(wf["tasks"])

    # 预渲染每卡
    plan = []
    for t in ordered:
        body, _ = _render(t["prompt"], inputs)
        title = t.get("title") or f"{name} · {t['id']}"
        title, _ = _render(title, inputs)
        plan.append({
            "id": t["id"],
            "title": title,
            "body": body,
            "role": t["role"],
            "skills": t.get("skills") or None,
            "parents": list(t.get("parents", []) or []),
            "gate": t.get("gate"),
            "priority": int(t.get("priority", 0)),
            "timeout": t.get("timeout"),
            "workspace": t.get("workspace", default_ws),
        })

    if dry:
        print(f"⚙ workflow『{name}』v{version}  request-id={request_id}")
        print(f"  inputs: {json.dumps(inputs, ensure_ascii=False)}")
        print(f"  WorkItem root:project={project_ref or wf.get('project_ref') or '(required)'}")
        for p in plan:
            parents = p["parents"] or ["(entry → ready after root decomposition)"]
            status = "blocked(HITL 人闸,sticky)" if p["gate"] == "human" else (
                "ready(起手即可派)" if not p["parents"] else "todo(被父卡 gate 住)")
            print(f"  ├─ {p['id']:<14} @{p['role']:<16} → {status}")
            print(f"  │    parents={parents}  skills={p['skills']}  ws={p['workspace']}")
            print(f"  │    {p['body'][:80]}{'…' if len(p['body']) > 80 else ''}")
        return {"workitem": None, "root": None, "tasks": {}, "request_id": request_id}

    effective_project = project_ref or wf.get("project_ref")
    if not effective_project:
        raise ValueError("project_ref is required for workflow instantiation")
    if workitems is None:
        from workitem_service import WorkItemService
        workitems = WorkItemService()
    created = workitems.create_with_root(
        _workitem_draft(wf, effective_project, inputs),
        "principal://workflow", request_id)
    manifest = created["workitem"]
    actual_board = manifest["runtime"]["board_ref"][len("kanban://"):]
    project_board = effective_project[len("project://"):] if effective_project.startswith("project://") else None
    if board and board not in {actual_board, project_board}:
        raise ValueError("board must match the WorkItem board or Project board")
    workitem_ref = "workitem://%s/%s" % (
        manifest["project_ref"][len("project://"):], manifest["id"])
    root_id = manifest["runtime"]["root_card_ref"].rsplit("/", 1)[1]
    children = []
    index_by_id = {item["id"]: index for index, item in enumerate(plan)}
    for item in plan:
        children.append({
            "step_key": item["id"], "title": item["title"],
            "body": _task_brief(manifest, workitem_ref, item),
            "assignee": item["role"], "skills": item["skills"],
            "parents": [index_by_id[parent] for parent in item["parents"]],
            "gate": item["gate"], "priority": item["priority"],
            "timeout": item["timeout"], "workspace_kind": item["workspace"],
        })
    if graph_writer is None:
        # ⛔ `kanban_tools.instantiate_template_graph` **已随 Hermes kanban 退役**
        #    (2026-08-11,ADR 0112)。模板图是 Hermes 独有概念,新后端上没有对应物。
        #
        # ⚠️ 退役那一程按 brief 附录 B.4 的「0 调用点」判它是死代码 —— **那张表数漏了这一处**
        #    (它在 `workflows/` 下,而计数是在 `brain-mcp/` 里 grep `K.<fn>` 三种别名做的)。
        #
        # 这里**响亮失败**而不是留一个 `AttributeError`:后者看起来像代码 bug,
        # 会让人去查拼写;而真实情况是一条**没迁完的路**,该被当成迁移缺口处理。
        #
        # ⚠️ 就算把建图函数换成 `backlog_backend.create_graph`,**这条路现在也仍然跑不通**:
        #    WorkItem 的 `board_ref` 是单段 `kanban://wi_<id>`(`workitem/manager.py`,
        #    且 `model.BOARD_REF` 的 pattern **不允许斜杠**),而新后端的板是
        #    `<project>/<unit>` 两段。两者结构上不兼容,要先裁决板 ref 的形状。
        #    详见 docs/TODO.md「WorkItem 的 board_ref 与新后端的板 slug 结构不兼容」。
        raise RuntimeError(
            "workflow instantiate 尚未迁到新执行面(ADR 0112):"
            "`kanban_tools.instantiate_template_graph` 已随 Hermes kanban 退役,"
            "而 WorkItem 的 board_ref(单段 `wi_<id>`)与新后端的板 slug(`<project>/<unit>`)"
            "结构不兼容 —— 见 docs/TODO.md。可显式传 `graph_writer=` 绕过本默认值。")
    graph = graph_writer(
        root_id, children, name,
        (manifest["execution_policy"].get("coordinator_role_ref") or "agent://cto")[len("agent://"):],
        board=actual_board)
    if graph.get("error"):
        raise RuntimeError(graph["error"])
    return {"workitem": manifest, "root": root_id, "tasks": graph["tasks"],
            "deduped": bool(created["deduped"] or graph.get("deduped")),
            "request_id": request_id}


# ── CLI ──────────────────────────────────────────────────────────────────
def _parse_sets(argv):
    """从 argv 抽 --set k=v(多次)与 --board/--run-id/--dry,返回 (opts, 剩余位置参数)。"""
    opts = {"sets": {}, "board": None, "project_ref": None, "run_id": None,
            "dry": False, "all": False}
    rest = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--set" and i + 1 < len(argv):
            k, _, v = argv[i + 1].partition("=")
            opts["sets"][k] = v
            i += 2
        elif a == "--board" and i + 1 < len(argv):
            opts["board"] = argv[i + 1]; i += 2
        elif a == "--project-ref" and i + 1 < len(argv):
            opts["project_ref"] = argv[i + 1]; i += 2
        elif a == "--run-id" and i + 1 < len(argv):
            opts["run_id"] = argv[i + 1]; i += 2
        elif a == "--dry":
            opts["dry"] = True; i += 1
        elif a == "--all":
            opts["all"] = True; i += 1
        else:
            rest.append(a); i += 1
    return opts, rest


def cmd_validate(argv):
    opts, rest = _parse_sets(argv)
    roles, skills = load_roster()
    project_refs = load_project_refs()
    paths = list_workflows() if (opts["all"] or not rest) else [rest[0]]
    if not paths:
        sys.exit("无 workflow 可校验(workflows/ 为空)")
    total_err = 0
    for path in paths:
        wf = _load_yaml(path)
        errs, warns = validate_workflow(
            wf, roles, skills, project_refs=project_refs, path=path)
        for w in warns:
            print(f"⚠ {w}")
        for e in errs:
            print(f"❌ {e}")
        if not errs:
            print(f"✅ {os.path.basename(path)} 校验通过")
        total_err += len(errs)
    sys.exit(1 if total_err else 0)


def cmd_show(argv):
    opts, rest = _parse_sets(argv)
    if not rest:
        sys.exit("用法:workflow.py show <yaml> [--set k=v ...]")
    wf = _load_yaml(rest[0])
    roles, skills = load_roster()
    errs, warns = validate_workflow(
        wf, roles, skills, project_refs=load_project_refs(), path=rest[0])
    for w in warns:
        print(f"⚠ {w}")
    if errs:
        for e in errs:
            print(f"❌ {e}")
        sys.exit("(先修校验错误再预览)")
    instantiate(wf, board=opts["board"], project_ref=opts["project_ref"],
                overrides=opts["sets"], run_id=opts["run_id"], dry=True)


def cmd_instantiate(argv):
    opts, rest = _parse_sets(argv)
    if not rest:
        sys.exit("用法:workflow.py instantiate <yaml> [--board s] [--set k=v] [--run-id id] [--dry]")
    wf = _load_yaml(rest[0])
    roles, skills = load_roster()
    errs, _ = validate_workflow(
        wf, roles, skills, project_refs=load_project_refs(), path=rest[0])
    if errs:
        for e in errs:
            print(f"❌ {e}")
        sys.exit("❌ 校验未过,拒绝实例化(改 yaml 再来)")
    if opts["dry"]:
        instantiate(wf, board=opts["board"], project_ref=opts["project_ref"],
                    overrides=opts["sets"], run_id=opts["run_id"], dry=True)
        return
    out = instantiate(wf, board=opts["board"], project_ref=opts["project_ref"],
                      overrides=opts["sets"], run_id=opts["run_id"])
    print(f"✅ 已实例化『{wf['name']}』→ WorkItem {out['workitem']['id']} + {len(out['tasks'])} Cards")
    print(f"   root={out['root']}  steps={json.dumps(out['tasks'], ensure_ascii=False)}")
    print("   dispatcher 下一 tick 自动认领起手卡;人闸卡停在 Blocked 列等创始人放行。")


def cmd_list(argv):
    paths = list_workflows()
    if not paths:
        print(f"(workflows/ 为空:{WORKFLOWS_DIR})")
        return
    roles, skills = load_roster()
    project_refs = load_project_refs()
    for path in paths:
        wf = _load_yaml(path)
        errs, _ = validate_workflow(
            wf, roles, skills, project_refs=project_refs, path=path)
        n = len(wf.get("tasks", []) or [])
        trig = (wf.get("trigger") or {}).get("type", "manual")
        flag = "✅" if not errs else "❌"
        print(f"{flag} {wf.get('name','?'):<32} v{wf.get('version','?')}  {n} 步  触发={trig}  ({os.path.basename(path)})")


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    cmd, argv = sys.argv[1], sys.argv[2:]
    if cmd == "validate":
        cmd_validate(argv)
    elif cmd == "show":
        cmd_show(argv)
    elif cmd == "instantiate":
        cmd_instantiate(argv)
    elif cmd == "list":
        cmd_list(argv)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()

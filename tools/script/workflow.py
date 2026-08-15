#!/usr/bin/env python3
"""Fixed business procedure: template -> WorkItem + root Card DAG.

ADR 0116 retired workflow as a first-class concept.  What survives here is not a
layer but a single internal helper: `reflux_adapter` needs "create one WorkItem
whose root carries a role and a payload", and this is where that lives until the
learning-reflux chain is decoupled from it (see docs/TODO.md).

A template beside this file is a reusable description of role x step order x
dependency edges.  This script creates the business WorkItem and root Card, then
materializes the Card DAG through Brain's Backlog single writer; it owns no run
state and no scheduler.

There is no engine, no new table, and no scheduler: step order is just Backlog
`dependencies`, root is the completion/acceptance anchor, template identity
lives in persistent step markers and graph metadata, readiness is computed from
the DAG on demand, and run ordering belongs to oc.db.

Subcommands (bare argv):
  workflow.py validate [<yaml>|--all]     role in roster / skills declared /
                                          acyclic / placeholders in inputs;
                                          any drift exits non-zero
  workflow.py show <yaml> [--set k=v]     dry preview: rendered topology, each
                                          card's prompt, resulting state
  workflow.py instantiate <yaml> [opts]   create the WorkItem and root graph
  workflow.py list                        list every template beside this engine

instantiate opts:
  --project-ref <ref>  owning Project (defaults to the template's project_ref)
  --board <p/u>        compatibility assertion; must match the generated
                       WorkItem unit board exactly
  --set k=v            override inputs[k] (repeatable)
  --run-id <id>        idempotency key; reusing one never duplicates cards
  --dry                print the cards without writing the board (alias of show)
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

# ── Path anchors ────────────────────────────────────────────────────────────
HERE = os.path.dirname(os.path.abspath(__file__))        # tools/script
TEMPLATES_DIR = HERE                                     # the surviving template sits beside the engine
ROOT = os.path.dirname(os.path.dirname(HERE))            # repo root
ROSTER_YAML = os.path.join(ROOT, "team", "core", "roster.yaml")  # Team business-role truth
DOMAIN_SURFACES_JSON = os.path.join(ROOT, ".gen", "domain-surfaces.v2.json")

# Brain's Storage/Backlog/WorkItem modules.
_BRAIN = os.path.join(ROOT, "brain-mcp")
if _BRAIN not in sys.path:
    sys.path.insert(0, _BRAIN)
# Import _paths first: it bootstraps the flat sys.path layout.
try:
    import _paths  # noqa: F401
except ImportError:
    pass
import _repo

PLACEHOLDER = re.compile(r"\{\{\s*([^}\s]+)\s*\}\}")  # any non-blank token, so typos get flagged too
WORKFLOW_NAME = re.compile(r"^[a-z0-9](?:[a-z0-9._-]{0,126}[a-z0-9])?$")
PROJECT_REF = re.compile(r"^project://[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$")
GATE_KINDS = {"human"}
WORKSPACE_KINDS = {"scratch", "worktree"}


# ── Loading ─────────────────────────────────────────────────────────────────
def _load_yaml(path):
    if not os.path.isfile(path):
        sys.exit(f"❌ 文件不存在:{path}")
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def load_roster():
    """Return every executable identity and Team-owned skill.

    Business roles come from Team and are flattened through ``role_view``.
    System operators deliberately do *not* live in Team after the Agent Profile
    split; their shared source is DomainSurface v2.  Runtime validation must join
    those two sibling declarations instead of pulling system roles back into
    Team just to make an unattended Workflow executable.
    """
    sys.path.insert(0, os.path.join(ROOT, "team"))
    import resolver as rres  # noqa: E402
    d = _load_yaml(ROSTER_YAML)
    roles, skills = set(), set()
    for r in d.get("roles", []) or []:
        v = rres.role_view(r, d)
        roles.add(v["name"])
        skills.update(v["skills"])

    with open(DOMAIN_SURFACES_JSON, encoding="utf-8") as f:
        surfaces = json.load(f)
    if surfaces.get("schema") != "oc.domain-surface-catalog/2":
        raise ValueError("unsupported DomainSurface catalog")
    for surface in surfaces.get("domains") or []:
        operator = surface.get("operator") or {}
        operator_id = str(operator.get("id") or "").strip()
        if operator_id:
            roles.add(operator_id)
    return roles, skills


def load_project_refs():
    """Return the active Project enum through the citizen-model API.

    In Brain, the injected Store is authoritative.  Standalone source validation
    has no runtime Store by design, so it falls back to the same reviewed
    ``project/core`` declarations that are being validated.  Only the explicit
    unbound-store error selects that path; a malformed or failing live Store
    remains loud.
    """
    import _repo
    project_model = _repo.project_api()
    try:
        return set(project_model.Project.refs())
    except Exception as error:  # narrowed after the lazy domain import above
        from domain.store import StoreError
        if not isinstance(error, StoreError) or "store 实现未注入" not in str(error):
            raise
    core = os.path.join(ROOT, "project", "core")
    refs = set()
    for filename in sorted(os.listdir(core)):
        if not filename.endswith(".yaml") or filename == "labels.yaml":
            continue
        row = _load_yaml(os.path.join(core, filename))
        if (row.get("status") or "active") == "active" and row.get("slug"):
            refs.add("project://" + str(row["slug"]))
    return refs


def list_workflows():
    if not os.path.isdir(TEMPLATES_DIR):
        return []
    return sorted(
        os.path.join(TEMPLATES_DIR, f)
        for f in os.listdir(TEMPLATES_DIR)
        if f.endswith((".yaml", ".yml"))
    )


# ── Rendering ({{inputs}}) ──────────────────────────────────────────────────
def _render(text, inputs):
    """Substitute {{key}} with inputs[key]; lists join with 、, scalars stringify.

    Returns (rendered text, referenced keys). Unknown keys are left alone here —
    validate reports them."""
    if not isinstance(text, str):
        return text, set()
    used = set()

    def sub(m):
        k = m.group(1)
        used.add(k)
        v = inputs.get(k, m.group(0))  # missing keys stay verbatim; validate catches them
        if isinstance(v, (list, tuple)):
            return "、".join(str(x) for x in v)
        return str(v)

    return PLACEHOLDER.sub(sub, text), used


def _referenced_keys(text):
    return set(PLACEHOLDER.findall(text)) if isinstance(text, str) else set()


# ── Topology ────────────────────────────────────────────────────────────────
def topo_sort(tasks):
    """Kahn topological sort. Raises ValueError naming the nodes in the cycle."""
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


# ── Validation: any drift exits non-zero, matching adr/scripts/validate-adr.py
def validate_workflow(wf, roles, skills, *, project_refs=None, path=""):
    """Return (errors, warnings)."""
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

    trigger_type = str((wf.get("trigger") or {}).get("type") or "manual")
    automation = wf.get("automation") or {}
    if not isinstance(automation, dict):
        errs.append(f"{tag}automation 必须是对象")
        automation = {}
    mode = automation.get("mode")
    if mode is not None and mode not in {"mode-a", "mode-b"}:
        errs.append(f"{tag}automation.mode 只支持 mode-a/mode-b")
    if trigger_type in {"cron", "event"} and mode != "mode-a":
        errs.append(f"{tag}{trigger_type} Workflow 必须显式 automation.mode=mode-a")
    preferred = automation.get("preferred_hand_refs") or []
    allowed = automation.get("allowed_hand_refs") or []
    for field, refs in (("preferred_hand_refs", preferred), ("allowed_hand_refs", allowed)):
        if not isinstance(refs, list):
            errs.append(f"{tag}automation.{field} 必须是列表")
            continue
        if len(refs) != len(set(refs)):
            errs.append(f"{tag}automation.{field} 不得重复")
        for ref in refs:
            if not re.fullmatch(r"hand://[A-Za-z0-9][A-Za-z0-9._~/-]{0,254}", str(ref or "")):
                errs.append(f"{tag}automation.{field} 含非法 HandRef:{ref!r}")
    if isinstance(preferred, list) and isinstance(allowed, list) and allowed \
            and not set(preferred) <= set(allowed):
        errs.append(f"{tag}automation.preferred_hand_refs 必须是 allowed_hand_refs 子集")

    tasks = wf.get("tasks")
    if not isinstance(tasks, list) or not tasks:
        errs.append(f"{tag}tasks 必须是非空列表")
        return errs, warns

    # Required node fields, and ids must be unique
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
        if "priority" in t:
            errs.append(
                f"{where}({tid}) priority 已退役;Card 不再保存优先级,"
                "请由手在当前上下文中决定执行顺序")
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

    # parents must exist, and the graph must be acyclic
    for t in tasks:
        for p in t.get("parents", []) or []:
            if p not in idset:
                errs.append(f"{tag}{t.get('id')} 的 parent『{p}』不存在")
    if not errs:  # skip topology while ids are missing or parents dangle, or it false-positives
        try:
            topo_sort(tasks)
        except ValueError as e:
            errs.append(f"{tag}{e}")

    # Placeholders must be declared inputs
    inputs = wf.get("inputs", {}) or {}
    for t in tasks:
        for field in ("prompt", "title"):
            for k in _referenced_keys(t.get(field, "")):
                if k not in inputs:
                    errs.append(f"{tag}{t.get('id')}.{field} 引用了未声明的 input『{{{{{k}}}}}』")

    # Soft hint: the role does not normally carry this skill. Not drift.
    rolemap = {}
    for r in (_load_yaml(ROSTER_YAML).get("roles", []) or []):
        rolemap[r["name"]] = set(r.get("skills", []) or [])
    for t in tasks:
        role, have = t.get("role"), rolemap.get(t.get("role"), set())
        for s in t.get("skills", []) or []:
            if role in rolemap and s not in have:
                warns.append(f"{tag}{t.get('id')}:角色『{role}』平时不带 skill『{s}』(实例化时会强加载,确认有意)")

    return errs, warns


# ── Instantiation ───────────────────────────────────────────────────────────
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
    automation = wf.get("automation") if isinstance(wf.get("automation"), dict) else {}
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
            "preferred_hand_refs": list(automation.get("preferred_hand_refs") or []),
            "allowed_hand_refs": list(automation.get("allowed_hand_refs") or []),
            "workflow_ref": "workflow://%s" % name,
        },
        "autonomy": automation.get("mode"),
    }


def _producer_actor():
    """Workflow is provenance, never a fake tenant owner."""
    try:
        import storage_port
        principal = storage_port.principal()
    except Exception:  # noqa: BLE001 -- offline CLI keeps the deployment default
        principal = os.environ.get("OC_MCP_PRINCIPAL") or "founder"
    return "principal://%s" % str(principal).replace("principal://", "", 1)


def _wake_runners(manifest):
    """Best-effort wake hint after the authoritative graph is durable."""
    try:
        import runner_node
        owner_ref = str(manifest.get("created_by_ref") or _producer_actor())
        owner = owner_ref.replace("principal://", "", 1)
        project = str(manifest.get("project_ref") or "").replace("project://", "", 1)
        return runner_node.kick(owner, project)
    except Exception as error:  # noqa: BLE001 -- polling remains the correctness path
        return {"ok": False, "error": "%s:%s" % (type(error).__name__, error)}


def _wire_runtime():
    """Bind the same Storage/Backlog ports as the Brain service composition root."""
    import wiring
    wiring.wire(required_storage=True)


def _task_brief(manifest, workitem_ref, item):
    unit_ref = _repo.workitem_api().work_unit_ref(manifest["context"])
    criteria = "\n".join("- " + value for value in manifest["success_criteria"])
    constraints = "\n".join("- " + value for value in manifest["constraints"])
    return (
        "WorkItem: %s\nCurrent Task: %s\nRole: agent://%s\n\n"
        "Relevant success criteria:\n%s\n\nConstraints:\n%s\n\n"
        "Context refs:\n- %s\n\nExpected output and validation:\n%s"
        % (workitem_ref, item["title"], item["role"], criteria, constraints,
              unit_ref, item["body"])
    )


def _is_create_conflict(error):
    """Keep the Workflow layer compatible with both current and legacy stores."""
    kinds = []
    try:
        from domain import ConflictError
        kinds.append(ConflictError)
    except Exception:  # noqa: BLE001 -- offline workflow validation has no citizen runtime
        pass
    try:
        from workitem_errors import WorkItemConflict
        kinds.append(WorkItemConflict)
    except Exception:  # noqa: BLE001 -- same offline compatibility boundary
        pass
    return bool(kinds) and isinstance(error, tuple(kinds))


def _adopt_existing_run(workitems, project_ref, actor, request_id, workflow):
    """Load and verify the producer-owned instance behind a stable run identity."""
    manifest = workitems.get_by_create_request(project_ref, actor, request_id)
    policy = manifest.get("execution_policy") or {}
    expected = "workflow://%s" % workflow
    if (manifest.get("project_ref") != project_ref
            or manifest.get("created_by_ref") != actor
            or policy.get("workflow_ref") != expected):
        raise RuntimeError("stable workflow run identity belongs to a different instance")
    return manifest


def instantiate(wf, *, board=None, project_ref=None, overrides=None, run_id=None,
                dry=False, workitems=None, graph_writer=None, wake=None,
                created_by_ref=None, graph_reader=None):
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

    # Pre-render every card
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
    use_default_wake = workitems is None
    if workitems is None:
        _wire_runtime()
        from workitem_service import WorkItemService
        workitems = WorkItemService()
    actor = created_by_ref or _producer_actor()
    template_drift = False
    try:
        created = workitems.create_with_root(
            _workitem_draft(wf, effective_project, inputs), actor, request_id)
    except Exception as error:  # noqa: BLE001 -- only the typed conflict is adopted
        if not _is_create_conflict(error):
            raise
        manifest = _adopt_existing_run(
            workitems, effective_project, actor, request_id, name)
        created = {"workitem": manifest, "deduped": True}
        template_drift = True
    manifest = created["workitem"]
    actual_board = manifest["runtime"]["board_ref"][len("kanban://"):]
    if board and board != actual_board:
        raise ValueError("board must exactly match the WorkItem '<project>/<unit>' board")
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
            "gate": item["gate"],
            "timeout": item["timeout"], "workspace_kind": item["workspace"],
        })
    if graph_writer is None:
        from backlog_graph_writer import instantiate_template_graph, inspect_template_graph
        graph_writer = instantiate_template_graph
        graph_reader = graph_reader or inspect_template_graph
    graph = None
    if created.get("deduped") and callable(graph_reader):
        observed = graph_reader(root_id, name, board=actual_board)
        if observed.get("error"):
            raise RuntimeError(observed["error"])
        if observed.get("complete"):
            graph = observed
    if graph is None:
        graph = graph_writer(
            root_id, children, name,
            (manifest["execution_policy"].get("coordinator_role_ref") or "agent://cto")[len("agent://"):],
            board=actual_board)
    if graph.get("error"):
        raise RuntimeError(graph["error"])
    kick = wake(manifest) if callable(wake) else (_wake_runners(manifest) if use_default_wake else None)
    return {"workitem": manifest, "root": root_id, "tasks": graph["tasks"],
            "deduped": bool(created["deduped"] or graph.get("deduped")),
            "template_drift": template_drift,
            "request_id": request_id, "kick": kick}


# ── CLI ─────────────────────────────────────────────────────────────────────
def _parse_sets(argv):
    """Pull --set k=v (repeatable) plus --board/--run-id/--dry out of argv.

    Returns (opts, remaining positional args)."""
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
        sys.exit("无模板可校验")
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
    print("   起手卡由 DAG 现算为 ready，Hand 经 work lease 拉取；人闸卡停在 Blocked 等创始人放行。")


def cmd_list(argv):
    paths = list_workflows()
    if not paths:
        print(f"(无模板:{TEMPLATES_DIR})")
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

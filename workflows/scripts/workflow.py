#!/usr/bin/env python3
"""workflow.py — OC 声明式工作流定义层(ADR 0019,native-aligned)。

一份 `workflows/*.yaml` = 可保存、可复用的【角色 × 步骤顺序 × 依赖边 × 触发】编排模板;
本脚本把它【实例化】展开成一张 kanban task-DAG —— 节点→card(assignee=roster 角色)、
依赖边→task_links —— 之后由原生 Hermes dispatcher 单写者执行。

骑原生执行/追踪/路由底座(ADR 0019 修正版):
  - 步骤顺序 = 原生 `parents`(task_links),与 kanban_swarm.create_swarm 同范式;
  - 携带 workflow 身份 = 原生 `tasks.workflow_template_id` / `current_step_key` 两列
    (原生 v2 前向兼容列:只存/只过滤、暂不路由 —— 见 kanban_db.py:1006);
  - 不引擎、不新表、不调度器;就绪/gating/spawn 全归原生(别造第二个调度器)。

子命令(裸 argv):
  workflow.py validate [<yaml>|--all]          校验(role∈roster / skills∈已声明 / 无环 / 占位符∈inputs);漂移即非零退出
  workflow.py show <yaml> [--set k=v ...]       干跑预览:渲染后的拓扑+每卡 prompt+将得状态(不写 board)
  workflow.py instantiate <yaml> [opts]         展开成 kanban DAG(写 board);opts 见下
  workflow.py list                              列出 workflows/ 下所有模板

instantiate opts:
  --board <slug>      目标看板(默认=当前看板,由原生 env/current 文件解析)
  --set k=v           覆盖 inputs[k](可多次)
  --run-id <id>       实例幂等键的运行号(默认=当前时间戳;同号重跑不重复建卡)
  --dry               只打印将建的卡,不写 board(= show 的别名)
"""
import json
import os
import re
import sys
import time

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
# 否则扁平 `import hermes_native`(v1 instantiate + v2 agent runner 都用)会 ModuleNotFoundError。
try:
    import _paths  # noqa: F401
except ImportError:
    pass

PLACEHOLDER = re.compile(r"\{\{\s*([^}\s]+)\s*\}\}")  # 任意非空白非}的 token 即占位符(中文/typo 也要被 flag)
GATE_KINDS = {"human"}
WORKSPACE_KINDS = {"scratch", "worktree"}


# ── shape 检测(向后兼容铁律)──────────────────────────────────────────────────
# yaml 有 `tasks:` → v1(骑 kanban 异步 DAG,本文件,零改动);有 `nodes:` → v2(workflow_v2.py)。
# 现有 5 个 workflow 全是 tasks: → 永不进 v2 代码路径。
def is_v2(wf):
    return isinstance(wf, dict) and "nodes" in wf and "tasks" not in wf


def _v2():
    import workflow_v2
    return workflow_v2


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
def validate_workflow(wf, roles, skills, *, path=""):
    """返回 (errors:list[str], warnings:list[str])。"""
    errs, warns = [], []
    tag = f"[{os.path.basename(path)}] " if path else ""

    name = wf.get("name")
    if not name:
        errs.append(f"{tag}缺顶层 name")
    if "version" not in wf:
        errs.append(f"{tag}缺顶层 version")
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
def instantiate(wf, *, board=None, overrides=None, run_id=None, dry=False):
    """把 wf 展开成 kanban DAG。dry=True 只打印不写。返回 {anchor, tasks:{id:card_id}}。"""
    name = wf["name"]
    version = wf.get("version", 1)
    inputs = dict(wf.get("inputs", {}) or {})
    inputs.update(overrides or {})
    run_id = run_id or str(int(time.time()))
    defaults = wf.get("defaults", {}) or {}
    tenant = defaults.get("tenant")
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
        print(f"⚙ workflow『{name}』v{version}  实例 run-id={run_id}  board={board or '(current)'}")
        print(f"  inputs: {json.dumps(inputs, ensure_ascii=False)}")
        print(f"  审计 anchor:⚙ workflow {name} v{version}(建后立即 complete=done)")
        for p in plan:
            parents = p["parents"] or ["(entry → 依赖 anchor=done → 起手 ready)"]
            status = "blocked(HITL 人闸,sticky)" if p["gate"] == "human" else (
                "ready(起手即可派)" if not p["parents"] else "todo(被父卡 gate 住)")
            print(f"  ├─ {p['id']:<14} @{p['role']:<16} → {status}")
            print(f"  │    parents={parents}  skills={p['skills']}  ws={p['workspace']}")
            print(f"  │    {p['body'][:80]}{'…' if len(p['body']) > 80 else ''}")
        return {"anchor": None, "tasks": {}}

    import hermes_native  # ADR 0033:经反腐层取 kanban_db(唯一 import 站点)
    kb = hermes_native.kb()

    created = {}
    with kb.connect_closing(board=board) as conn:
        # 审计 anchor:无父 → ready,立即 complete → done(仿 kanban_swarm root,仅留痕不派活)
        anchor_id = kb.create_task(
            conn,
            title=f"⚙ workflow {name} v{version}(实例 {run_id})",
            body=f"工作流『{name}』v{version} 实例化锚。inputs={json.dumps(inputs, ensure_ascii=False)}",
            created_by="workflow-instantiate",
            skills=["kanban-orchestrator"],
            tenant=tenant,
            board=board,
            idempotency_key=f"wf:{name}:v{version}:{run_id}:__anchor__",
        )
        kb.complete_task(
            conn, anchor_id,
            summary=f"workflow {name} v{version} 实例化 {len(plan)} 卡(run {run_id})",
            metadata={"kind": "oc_workflow_v1", "name": name, "version": version, "run_id": run_id},
        )
        kb.add_comment(
            conn, anchor_id, "workflow-instantiate",
            "[workflow:anchor] " + json.dumps(
                {"name": name, "version": version, "run_id": run_id,
                 "inputs": inputs, "steps": [p["id"] for p in plan]},
                ensure_ascii=False),
        )

        # 拓扑序建卡:parents 映射到已建父卡 id;状态由原生按 parents 自动派生
        for p in plan:
            parent_ids = [created[pp] for pp in p["parents"]]
            ws_kind = p["workspace"]
            branch = f"wf/{name}/{p['id']}" if ws_kind == "worktree" else None
            cid = kb.create_task(
                conn,
                title=p["title"],
                body=p["body"],
                assignee=p["role"],
                created_by="workflow-instantiate",
                parents=parent_ids,
                skills=p["skills"],
                priority=p["priority"],
                max_runtime_seconds=p["timeout"],
                tenant=tenant,
                workspace_kind=ws_kind,
                branch_name=branch,
                board=board,
                # HITL 人闸:直接 park 在 blocked(initial_status 优先于 parents 派生)
                initial_status="blocked" if p["gate"] == "human" else "running",
                idempotency_key=f"wf:{name}:v{version}:{run_id}:{p['id']}",
            )
            created[p["id"]] = cid

            # 人闸:补发 sticky 『blocked』事件,否则 recompute_ready 会在父卡完成后
            # 自动 blocked→ready 放行(create_task 只发 'created' 事件,不 sticky)。
            # 见 kanban_db.py:_has_sticky_block —— 认最近一条 blocked/unblocked 事件。
            if p["gate"] == "human":
                with kb.write_txn(conn):
                    kb._append_event(conn, cid, "blocked", {
                        "reason": f"HITL 人闸:创始人审阅后在 webui 点 Unblock(交 @{p['role']} 执行)或直接 Complete 放行",
                        "by": "workflow-instantiate",
                    })

            # 携带 workflow 身份到原生 v2 列(只存/可过滤,原生暂不据此路由)
            with kb.write_txn(conn):
                conn.execute(
                    "UPDATE tasks SET workflow_template_id = ?, current_step_key = ? WHERE id = ?",
                    (name, p["id"], cid),
                )

    return {"anchor": anchor_id, "tasks": created}


# ── CLI ──────────────────────────────────────────────────────────────────
def _parse_sets(argv):
    """从 argv 抽 --set k=v(多次)与 --board/--run-id/--dry,返回 (opts, 剩余位置参数)。"""
    opts = {"sets": {}, "board": None, "run_id": None, "dry": False, "all": False,
            "checkpoint": None, "resume": False}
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
        elif a == "--run-id" and i + 1 < len(argv):
            opts["run_id"] = argv[i + 1]; i += 2
        elif a == "--checkpoint" and i + 1 < len(argv):
            opts["checkpoint"] = argv[i + 1]; i += 2
        elif a == "--resume":
            opts["resume"] = True; i += 1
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
    paths = list_workflows() if (opts["all"] or not rest) else [rest[0]]
    if not paths:
        sys.exit("无 workflow 可校验(workflows/ 为空)")
    total_err = 0
    for path in paths:
        wf = _load_yaml(path)
        if is_v2(wf):
            errs, warns = _v2().validate_v2(wf, roles, path=path)
        else:
            errs, warns = validate_workflow(wf, roles, skills, path=path)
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
    if is_v2(wf):
        errs, warns = _v2().validate_v2(wf, roles, path=rest[0])
        for w in warns:
            print(f"⚠ {w}")
        if errs:
            for e in errs:
                print(f"❌ {e}")
            sys.exit("(先修校验错误再预览)")
        meta = wf.get("meta") or {}
        print(f"⚙ v2 图『{meta.get('name')}』v{meta.get('version','?')}  tags={meta.get('tags', [])}")
        print(f"  state: {[f['name'] + (':' + f.get('reducer','') if f.get('reducer') else '') for f in (wf.get('state_schema') or {}).get('fields', [])]}")
        for n in wf.get("nodes", []):
            print(f"  ◆ {n['id']:<14} [{n.get('kind')}]" + (f" @{n['role']}" if n.get('role') else ""))
        for e in wf.get("edges", []) or []:
            print(f"  → {e['from']} → {e['to']}")
        for ce in wf.get("conditional_edges", []) or []:
            print(f"  ⑂ {ce['from']} ?{(ce.get('router') or {}).get('kind')} → {ce.get('cases')}")
        for fk in wf.get("forks", []) or []:
            print(f"  ⇉ {fk.get('id')} map({fk.get('source_field')}) → {fk.get('worker_node')} ⇉ {fk.get('collect_into')}")
        return
    errs, warns = validate_workflow(wf, roles, skills, path=rest[0])
    for w in warns:
        print(f"⚠ {w}")
    if errs:
        for e in errs:
            print(f"❌ {e}")
        sys.exit("(先修校验错误再预览)")
    instantiate(wf, board=opts["board"], overrides=opts["sets"], run_id=opts["run_id"], dry=True)


def cmd_instantiate(argv):
    opts, rest = _parse_sets(argv)
    if not rest:
        sys.exit("用法:workflow.py instantiate <yaml> [--board s] [--set k=v] [--run-id id] [--dry]")
    wf = _load_yaml(rest[0])
    roles, skills = load_roster()
    errs, _ = validate_workflow(wf, roles, skills, path=rest[0])
    if errs:
        for e in errs:
            print(f"❌ {e}")
        sys.exit("❌ 校验未过,拒绝实例化(改 yaml 再来)")
    if opts["dry"]:
        instantiate(wf, board=opts["board"], overrides=opts["sets"], run_id=opts["run_id"], dry=True)
        return
    out = instantiate(wf, board=opts["board"], overrides=opts["sets"], run_id=opts["run_id"])
    print(f"✅ 已实例化『{wf['name']}』→ {len(out['tasks'])} 卡 + 审计 anchor {out['anchor']}")
    print(f"   anchor={out['anchor']}  steps={json.dumps(out['tasks'], ensure_ascii=False)}")
    print("   dispatcher 下一 tick 自动认领起手卡;人闸卡停在 Blocked 列等创始人放行。")


def cmd_list(argv):
    paths = list_workflows()
    if not paths:
        print(f"(workflows/ 为空:{WORKFLOWS_DIR})")
        return
    roles, skills = load_roster()
    for path in paths:
        wf = _load_yaml(path)
        if is_v2(wf):
            errs, _ = _v2().validate_v2(wf, roles, path=path)
            meta = wf.get("meta") or {}
            n = len(wf.get("nodes", []) or [])
            flag = "✅" if not errs else "❌"
            print(f"{flag} {meta.get('name','?'):<32} v{meta.get('version','?')}  {n} 节点  [v2 图]  ({os.path.basename(path)})")
        else:
            errs, _ = validate_workflow(wf, roles, skills, path=path)
            n = len(wf.get("tasks", []) or [])
            trig = (wf.get("trigger") or {}).get("type", "manual")
            flag = "✅" if not errs else "❌"
            print(f"{flag} {wf.get('name','?'):<32} v{wf.get('version','?')}  {n} 步  触发={trig}  ({os.path.basename(path)})")


def cmd_run(argv):
    """v2 同步执行 state-graph。workflow.py run <v2-yaml> [--set k=v] [--checkpoint p] [--resume]
    遇 human_approval 未批 → 落 checkpoint 并退出(提示 resume)。"""
    opts, rest = _parse_sets(argv)
    if not rest:
        sys.exit("用法:workflow.py run <v2-yaml> [--set k=v] [--checkpoint p] [--resume]")
    wf = _load_yaml(rest[0])
    if not is_v2(wf):
        sys.exit("❌ run 仅用于 v2 图(nodes:);v1 模板(tasks:)用 instantiate")
    v2 = _v2()
    roles, _ = load_roster()
    errs, warns = v2.validate_v2(wf, roles, path=rest[0])
    for w in warns:
        print(f"⚠ {w}")
    if errs:
        for e in errs:
            print(f"❌ {e}")
        sys.exit("❌ 校验未过,拒绝执行")
    resume_state, approvals = None, set()
    if opts["resume"] and opts["checkpoint"] and os.path.isfile(opts["checkpoint"]):
        cp = json.load(open(opts["checkpoint"], encoding="utf-8"))
        resume_state = dict(cp["state"]); resume_state["__next__"] = cp.get("next")
        approvals = set(cp.get("approved", []))  # resume 时视已到的 human_approval 为已批
        if cp.get("next"):
            approvals.add(cp["next"])
    try:
        state = v2.run_graph(wf, opts["sets"], v2.default_runners(),
                             checkpoint_path=opts["checkpoint"], resume_state=resume_state,
                             approvals=approvals)
    except v2.HumanApprovalPending as e:
        print(f"⏸ human_approval 待批:{e.node_id}(已落 checkpoint {opts['checkpoint']})")
        print("   创始人审后:workflow.py run <yaml> --checkpoint <p> --resume")
        sys.exit(2)
    except v2.CardPending as e:
        cp = opts.get("checkpoint")
        if cp:  # 补 wf_path/board 使 checkpoint 自足 → resume-watch 可无参接手
            _enrich_checkpoint(cp, rest[0], opts.get("board") or os.environ.get("OC_WF_BOARD"))
        print(f"⏸ 非终端 agent 节点『{e.node_id}』已派卡 {e.card_id},挂起等它(及 kanban 子树)完成。")
        print(f"   已落 checkpoint {cp or '(未指定 --checkpoint,状态未持久!)'};卡完成后 resume-watch/try-resume 自动推进。")
        sys.exit(2)
    print(f"✅ workflow『{(wf.get('meta') or {}).get('name')}』执行完成。最终 state:")
    print(json.dumps(state, ensure_ascii=False, indent=2))


# ADR 0054 L3:活 checkpoint 目录(watcher 扫它)。checkpoint 自带 wf_path+board → 自足恢复。
_CP_DIR = os.environ.get("OC_WF_CP_DIR",
                         os.path.join(os.environ.get("HERMES_HOME", os.path.expanduser("~/.hermes")), "wf-checkpoints"))


def _enrich_checkpoint(cp_path, wf_path, board):
    """给 run_graph 落的裸 checkpoint(只有 next/state/ts)补上 wf_path+board,使 watcher 自足。"""
    try:
        cp = json.load(open(cp_path, encoding="utf-8"))
    except (OSError, ValueError):
        return
    cp["wf_path"] = os.path.abspath(wf_path)
    if board is not None:
        cp["board"] = board
    with open(cp_path, "w", encoding="utf-8") as f:
        json.dump(cp, f, ensure_ascii=False)


def _resume_one(cp_path):
    """尝试推进一个挂起的 v2 run(自足:wf_path+board 读自 checkpoint)。
    返回 (status, detail):pending(卡未完)/ done(整图跑完,已删 cp)/ suspended(又挂在下张卡)/
    human(待人批)/ error。不 sys.exit,供 watcher 批量调。"""
    try:
        cp = json.load(open(cp_path, encoding="utf-8"))
    except (OSError, ValueError) as e:
        return ("error", f"读 checkpoint 失败:{e}")
    wf_path, board = cp.get("wf_path"), cp.get("board")
    node, state = cp.get("next"), (cp.get("state") or {})
    card_id = (state.get("__cards__") or {}).get(node)
    if not wf_path or not os.path.isfile(wf_path):
        return ("error", f"checkpoint 缺可用 wf_path({wf_path})")
    if not card_id:
        return ("error", f"无挂起 agent 卡(next={node})")
    wf = _load_yaml(wf_path)
    import hermes_native
    kb = hermes_native.kb()
    with kb.connect_closing(board=board) as conn:
        task = kb.get_task(conn, card_id)
        status = getattr(task, "status", None) if task else None
        if status != "done":
            return ("pending", f"卡 {card_id} status={status}")
        summary = kb.latest_summary(conn, card_id) or getattr(task, "result", "") or ""
    v2 = _v2()
    rs = dict(state); rs["__next__"] = node
    try:
        v2.run_graph(wf, {}, v2.default_runners(), resume_state=rs,
                     card_results={node: summary}, checkpoint_path=cp_path)
    except v2.CardPending as e:
        _enrich_checkpoint(cp_path, wf_path, board)  # run_graph 覆写了裸 cp,补回 wf_path/board
        return ("suspended", f"又挂在下张卡:node={e.node_id} card={e.card_id}")
    except v2.HumanApprovalPending as e:
        _enrich_checkpoint(cp_path, wf_path, board)
        return ("human", f"待人批:{e.node_id}")
    try:
        os.remove(cp_path)
    except OSError:
        pass
    return ("done", f"卡 {card_id} 的 summary 已灌入 {node},整图跑完")


def cmd_try_resume(argv):
    """ADR 0054 L3:非终端 agent 派的卡(及子树)完成 → 取 summary → resume。
    workflow.py try-resume <v2-yaml> --checkpoint <cp> [--board <b>]"""
    opts, rest = _parse_sets(argv)
    cp_path = opts.get("checkpoint")
    if not rest or not cp_path:
        sys.exit("用法:workflow.py try-resume <v2-yaml> --checkpoint <cp> [--board <b>]")
    if not os.path.isfile(cp_path):
        sys.exit(f"❌ checkpoint 不存在:{cp_path}")
    # 补 wf_path/board 使 checkpoint 自足(watcher 也能接手)
    _enrich_checkpoint(cp_path, rest[0], opts.get("board") or os.environ.get("OC_WF_BOARD"))
    st, detail = _resume_one(cp_path)
    icon = {"done": "✅", "pending": "⏳", "suspended": "⏸", "human": "⏸", "error": "❌"}.get(st, "•")
    print(f"{icon} {st}:{detail}")
    sys.exit(0 if st in ("done", "pending") else 2)


def cmd_resume_watch(argv):
    """ADR 0054 L3 watcher:扫活 checkpoint 目录,对每个尝试 _resume_one。cron 反复调=卡完成自动推进。
    workflow.py resume-watch [--dir <checkpoints-dir>] [--quiet]  (默认 $HERMES_HOME/wf-checkpoints)
    --quiet:仅当有实质进展(done/suspended/error)才出声,否则静默(配 cron --no-agent 免刷屏)。"""
    cp_dir = os.environ.get("OC_WF_CP_DIR") or _CP_DIR
    quiet = "--quiet" in argv
    for i, a in enumerate(argv):
        if a == "--dir" and i + 1 < len(argv):
            cp_dir = argv[i + 1]
    if not os.path.isdir(cp_dir):
        if not quiet:
            print(f"(无活 checkpoint 目录 {cp_dir},watcher 空转)")
        return
    cps = sorted(f for f in os.listdir(cp_dir) if f.endswith(".json"))
    if not cps:
        if not quiet:
            print(f"(checkpoint 目录 {cp_dir} 空,无挂起 run)")
        return
    tally, actioned = {}, []
    for f in cps:
        st, detail = _resume_one(os.path.join(cp_dir, f))
        tally[st] = tally.get(st, 0) + 1
        line = f"  [{st}] {f} — {detail}"
        if st != "pending":          # pending=按兵不动,quiet 下不吭声
            actioned.append(line)
        if not quiet:
            print(line)
    if quiet and actioned:           # quiet:只报有进展的,附一句 tally
        for ln in actioned:
            print(ln)
        print(f"resume-watch:{tally}")
    elif not quiet:
        print(f"resume-watch 扫 {len(cps)} 个:{tally}")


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
    elif cmd == "run":
        cmd_run(argv)
    elif cmd == "try-resume":
        cmd_try_resume(argv)
    elif cmd == "resume-watch":
        cmd_resume_watch(argv)
    elif cmd == "list":
        cmd_list(argv)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()

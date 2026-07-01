#!/usr/bin/env python3
"""workflow_v2.py — OC workflow v2:LangGraph 式 state-graph 抽象(ADR 待写)。

采用 LangGraph 的概念(state+reducer / nodes / edges / conditional_edges / map-fork / checkpoint),
但**运行时是一个薄的同步图执行器**(不引入 LangGraph 运行时,不替代 v1 的 kanban 异步 DAG)。
shape 检测(workflow.py):yaml 有 `tasks:` → v1(骑 kanban,异步,零改动);有 `nodes:` → v2(本模块)。

v2 schema(meta/state_schema/nodes/edges/conditional_edges/forks/checkpoint)见 SCHEMA.md。
节点执行经**可插拔 runner**(llm/tool/code/human_approval),便于回归测试用 stub。
"""
import json
import os
import re
import time

_PH = re.compile(r"\{\{\s*([^}\s]+)\s*\}\}")
# ADR 0054:agent 节点 = 把节点派成一张 kanban 卡、委派原生 kanban 异步跑(下层执行/分解层)。
NODE_KINDS = {"llm", "tool", "code", "human_approval", "agent"}
REDUCERS = {"overwrite", "append", "merge"}
ROUTER_KINDS = {"llm_classifier", "code_expr", "eval_tool"}


# ── state ───────────────────────────────────────────────────────────────────
_TYPE_DEFAULT = {"str": "", "list": list, "dict": dict, "int": 0, "bool": False, "float": 0.0}


def init_state(state_schema, inputs):
    """据 state_schema 初始化 state,inputs 覆盖同名字段。"""
    state = {}
    for f in (state_schema or {}).get("fields", []) or []:
        d = _TYPE_DEFAULT.get(f.get("type", "str"), "")
        state[f["name"]] = d() if callable(d) else d
    state.update(inputs or {})
    return state


def _reducer_of(state_schema, field):
    for f in (state_schema or {}).get("fields", []) or []:
        if f["name"] == field:
            return f.get("reducer", "overwrite")
    return "overwrite"


def apply_update(state, update, state_schema):
    """把 node 输出(dict of {field: value})按各 field 的 reducer 合并进 state。"""
    if not isinstance(update, dict):
        return state
    for field, val in update.items():
        red = _reducer_of(state_schema, field)
        cur = state.get(field)
        if red == "append":
            state[field] = (cur if isinstance(cur, list) else ([] if cur in (None, "") else [cur])) + \
                           (val if isinstance(val, list) else [val])
        elif red == "merge":
            base = dict(cur) if isinstance(cur, dict) else {}
            base.update(val if isinstance(val, dict) else {})
            state[field] = base
        else:
            state[field] = val
    return state


def render(text, state):
    """{{state.x}} 与 {{x}} 都从 state[x] 取;list→『、』连接。"""
    if not isinstance(text, str):
        return text

    def sub(m):
        k = m.group(1)
        if k.startswith("state."):
            k = k[6:]
        v = state.get(k, m.group(0))
        if isinstance(v, (list, tuple)):
            return "、".join(str(x) for x in v)
        return str(v)

    return _PH.sub(sub, text)


# ── 校验 ─────────────────────────────────────────────────────────────────────
def validate_v2(wf, roles, *, path=""):
    """返回 (errors, warnings)。"""
    errs, warns = [], []
    tag = f"[{os.path.basename(path)}] " if path else ""
    meta = wf.get("meta") or {}
    if not meta.get("name"):
        errs.append(f"{tag}缺 meta.name")
    if "version" not in meta:
        warns.append(f"{tag}建议 meta.version")

    nodes = wf.get("nodes")
    if not isinstance(nodes, list) or not nodes:
        errs.append(f"{tag}nodes 必须是非空列表")
        return errs, warns
    ids, idset = [], set()
    for i, n in enumerate(nodes):
        nid = n.get("id")
        if not nid:
            errs.append(f"{tag}nodes[{i}] 缺 id"); continue
        ids.append(nid)
        kind = n.get("kind")
        if kind not in NODE_KINDS:
            errs.append(f"{tag}node({nid}) kind『{kind}』非法(支持:{sorted(NODE_KINDS)})")
        if kind == "llm":
            if not n.get("prompt"):
                errs.append(f"{tag}node({nid}) llm 缺 prompt")
            role = n.get("role")
            if role and roles is not None and role not in roles:
                errs.append(f"{tag}node({nid}) role『{role}』不在 roster(漂移)")
        if kind == "tool" and not n.get("tool_ref"):
            errs.append(f"{tag}node({nid}) tool 缺 tool_ref")
        if kind == "code" and not n.get("code_ref"):
            errs.append(f"{tag}node({nid}) code 缺 code_ref")
        if kind == "agent":  # ADR 0054:派卡节点,role→assignee、prompt→卡 body
            if not n.get("prompt"):
                errs.append(f"{tag}node({nid}) agent 缺 prompt(=卡 body)")
            role = n.get("role")
            if not role:
                errs.append(f"{tag}node({nid}) agent 缺 role(=卡 assignee)")
            elif roles is not None and role not in roles:
                errs.append(f"{tag}node({nid}) role『{role}』不在 roster(漂移)")
    dups = sorted({x for x in ids if ids.count(x) > 1})
    if dups:
        errs.append(f"{tag}重复 node id:{dups}")
    idset = set(ids)

    # state_schema reducers 合法
    for f in (wf.get("state_schema") or {}).get("fields", []) or []:
        r = f.get("reducer", "overwrite")
        if r not in REDUCERS:
            errs.append(f"{tag}state field『{f.get('name')}』reducer『{r}』非法(支持:{sorted(REDUCERS)})")

    # forks 有 id + 指向存在
    fork_ids = set()
    for fk in wf.get("forks", []) or []:
        if fk.get("kind") != "map":
            errs.append(f"{tag}fork kind 暂只支持 map")
        fid = fk.get("id")
        if not fid:
            errs.append(f"{tag}fork 缺 id(OC 扩展:fork 在图里要可寻址)")
        else:
            fork_ids.add(fid)
        if fk.get("worker_node") not in idset:
            errs.append(f"{tag}fork({fid}) worker_node『{fk.get('worker_node')}』不存在")
    allnodes = idset | fork_ids

    # edges / conditional_edges 指向存在
    for e in wf.get("edges", []) or []:
        for end in ("from", "to"):
            if e.get(end) not in allnodes:
                errs.append(f"{tag}edge {end}『{e.get(end)}』不存在")
    for ce in wf.get("conditional_edges", []) or []:
        if ce.get("from") not in allnodes:
            errs.append(f"{tag}conditional_edge from『{ce.get('from')}』不存在")
        r = (ce.get("router") or {}).get("kind")
        if r not in ROUTER_KINDS:
            errs.append(f"{tag}conditional_edge({ce.get('from')}) router kind『{r}』非法(支持:{sorted(ROUTER_KINDS)})")
        for key, tgt in (ce.get("cases") or {}).items():
            if tgt not in allnodes:
                errs.append(f"{tag}conditional_edge({ce.get('from')}) case『{key}』→『{tgt}』不存在")

    # ADR 0054:agent 非终端(有出边)已由"派卡→挂起→卡完成 resume"支持(串行多步 agent DAG)。
    # 仍未支持:agent 作 fork worker(并行异步扇出 + 等齐)—— 留后续增量(fork 同步循环不 wait 卡完成)。
    agent_ids = {n.get("id") for n in nodes if n.get("kind") == "agent"}
    fork_workers = {fk.get("worker_node") for fk in (wf.get("forks") or [])}
    for aid in sorted(agent_ids & fork_workers):
        errs.append(f"{tag}node({aid}) agent 作 fork worker(并行异步扇出)暂不支持:fork 同步循环不会等卡完成,"
                    f"收集到的是 card_id 非结果。留 ADR 0054 后续增量;当前用串行 agent 链(edges)")

    # checkpoint at_nodes 合法
    cp = wf.get("checkpoint") or {}
    at = cp.get("at_nodes")
    if isinstance(at, list):
        for a in at:
            a2 = a.replace("after ", "").strip()
            if a2 not in allnodes:
                warns.append(f"{tag}checkpoint at_nodes『{a}』不在 nodes")

    # 占位符 ⊆ state 字段(prompt 引用的 {{x}} 须是 state 字段)
    fields = {f["name"] for f in (wf.get("state_schema") or {}).get("fields", []) or []}
    for n in nodes:
        for k in set(_PH.findall(n.get("prompt", "") or "")):
            kk = k[6:] if k.startswith("state.") else k
            if kk not in fields:
                warns.append(f"{tag}node({n.get('id')}).prompt 引用『{{{{{k}}}}}』不在 state_schema(运行时缺省为空串)")

    return errs, warns


# ── 图结构 ────────────────────────────────────────────────────────────────────
def _build_graph(wf):
    nodes = {n["id"]: n for n in wf.get("nodes", [])}
    forks = {f["id"]: f for f in (wf.get("forks", []) or []) if f.get("id")}
    static = {}     # from -> to
    for e in wf.get("edges", []) or []:
        static.setdefault(e["from"], e["to"])
    cond = {}        # from -> {router, cases}
    for ce in wf.get("conditional_edges", []) or []:
        cond[ce["from"]] = ce
    targets = set(static.values())
    for ce in cond.values():
        targets.update((ce.get("cases") or {}).values())
    for fk in forks.values():
        pass
    allids = set(nodes) | set(forks)
    # 修 flaky:fork 的 worker_node 只经 map 到达、绝不是图入口;不排除会混进 entries;
    # 且 entries 从 set 派生 → 多入口时 entries[0] 随 PYTHONHASHSEED 变(预存非确定性 bug)。
    # 解:排除 worker_node + sorted 稳定序。
    worker_nodes = {fk.get("worker_node") for fk in (wf.get("forks") or [])}
    entries = sorted(i for i in allids if i not in targets and i not in worker_nodes)
    return nodes, forks, static, cond, entries


# ── 路由 ─────────────────────────────────────────────────────────────────────
class _StateView:
    """给 code_expr 的受限 state 视图:state.x 读字段,只读。"""
    def __init__(self, d): self._d = d
    def __getattr__(self, k): return self._d.get(k)
    def get(self, k, default=None): return self._d.get(k, default)


def eval_router(router, state, runners):
    kind = router["kind"]
    if kind == "code_expr":
        # 受限 eval:仅暴露 state(只读视图)。表达式应返回路由 key。
        return str(eval(router["expr"], {"__builtins__": {}}, {"state": _StateView(state)}))
    if kind == "llm_classifier":
        out = runners["llm"]({"id": "__router__", "kind": "llm", "prompt": render(router["prompt"], state)}, state)
        # llm runner 返回 dict 或 str;取其文本/key
        if isinstance(out, dict):
            return str(out.get("__key__") or next(iter(out.values()), "")).strip()
        return str(out).strip()
    if kind == "eval_tool":
        out = runners["tool"]({"id": "__router__", "kind": "tool",
                               "tool_ref": router["tool_ref"], "args": router.get("args", {})}, state)
        if isinstance(out, dict):
            return str(out.get("__key__") or next(iter(out.values()), "")).strip()
        return str(out).strip()
    raise ValueError(f"未知 router kind:{kind}")


# ── 执行器(同步图运行)──────────────────────────────────────────────────────────
class HumanApprovalPending(Exception):
    """human_approval 节点未批 → 抛出(带 checkpoint,可 resume)。"""
    def __init__(self, node_id, state):
        self.node_id, self.state = node_id, state
        super().__init__(f"human_approval 待批:{node_id}")


class CardPending(Exception):
    """ADR 0054:非终端 agent 节点派卡后挂起 —— 等这张卡(及其 kanban 子树)完成再 resume。
    带 checkpoint(next=本 agent 节点,card_id 记在 state.__cards__),卡完成后 --resume 把 summary 灌回。"""
    def __init__(self, node_id, card_id, state):
        self.node_id, self.card_id, self.state = node_id, card_id, state
        super().__init__(f"agent 卡待完成:node={node_id} card={card_id}")


def _save_checkpoint(path, node_id, state):
    if not path:
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"next": node_id, "state": state, "ts": int(time.time())}, f, ensure_ascii=False)


def _cp_hit(checkpoint, node_id):
    if not checkpoint or not checkpoint.get("enabled"):
        return False
    at = checkpoint.get("at_nodes")
    if at == "all":
        return True
    return any(a.replace("after ", "").strip() == node_id for a in (at or []))


def run_graph(wf, inputs, runners, *, checkpoint_path=None, resume_state=None,
              approvals=None, card_results=None, max_steps=1000):
    """同步执行 v2 图。runners={kind: fn(node,state)->update_dict}。
    approvals=已批的 human_approval 节点 id 集合(resume 用)。
    card_results={agent_node_id: 卡完成 summary}(ADR 0054:非终端 agent 卡完成后 resume 时灌入)。返回最终 state。
    遇未批 human_approval 抛 HumanApprovalPending;遇非终端 agent 派卡抛 CardPending(均已落 checkpoint,可 resume)。"""
    nodes, forks, static, cond, entries = _build_graph(wf)
    state_schema = wf.get("state_schema")
    checkpoint = wf.get("checkpoint")
    approvals = approvals or set()

    state = resume_state if resume_state is not None else init_state(state_schema, inputs)
    cur = (resume_state and resume_state.get("__next__")) or (entries[0] if entries else None)
    if isinstance(state, dict):
        state.pop("__next__", None)

    steps = 0
    while cur is not None:
        steps += 1
        if steps > max_steps:
            raise RuntimeError(f"workflow 步数超限({max_steps}),疑似环")

        if cur in forks:  # ── map fork:对 source_field 每项跑 worker_node,收进 collect_into ──
            fk = forks[cur]
            items = state.get(fk["source_field"], []) or []
            wnode = nodes[fk["worker_node"]]
            results = []
            for it in (items if isinstance(items, list) else [items]):
                sub = dict(state); sub["__item__"] = it
                out = runners[wnode["kind"]](wnode, sub)
                results.append(out.get(wnode.get("writes", wnode["id"])) if isinstance(out, dict) else out)
            apply_update(state, {fk["collect_into"]: results}, state_schema)
            nxt = static.get(cur)
        else:  # ── 普通节点 ──
            node = nodes[cur]
            kind = node["kind"]
            if kind == "human_approval" and cur not in approvals:
                _save_checkpoint(checkpoint_path, cur, state)
                raise HumanApprovalPending(cur, state)
            # ADR 0054:agent 节点 resume —— 卡已完成,把 summary 灌入 writes 字段,不再派卡
            _agent_resumed = kind == "agent" and cur in (card_results or {})
            if _agent_resumed:
                apply_update(state, {node.get("writes", node["id"]): (card_results or {})[cur]}, state_schema)
                out = None
            else:
                out = runners[kind](node, state)
                if isinstance(out, dict):
                    apply_update(state, out, state_schema)
                elif out is not None:
                    apply_update(state, {node.get("writes", node["id"]): out}, state_schema)
            # 下一步:conditional 优先,否则 static edge
            if cur in cond:
                key = eval_router(cond[cur]["router"], state, runners)
                cases = cond[cur].get("cases") or {}
                nxt = cases.get(key, cases.get("__default__"))
            else:
                nxt = static.get(cur)
            # ADR 0054:agent 派卡(非 resume)且【非终端】→ 挂起,等这张卡(及 kanban 子树)完成再 resume。
            # next=本节点:resume 时重入,届时 cur∈card_results → 走上面的灌入分支、推进下游。
            if kind == "agent" and not _agent_resumed and nxt is not None:
                _ov = out.get(node.get("writes", node["id"])) if isinstance(out, dict) else None
                card_id = _ov.get("card_id") if isinstance(_ov, dict) else None
                state.setdefault("__cards__", {})[cur] = card_id
                _save_checkpoint(checkpoint_path, cur, state)
                raise CardPending(cur, card_id, state)

        if _cp_hit(checkpoint, cur):
            _save_checkpoint(checkpoint_path, nxt, state)
        cur = nxt

    return state


# ── 默认 runner(live 用;回归测试传 stub)─────────────────────────────────────
def default_runners():
    """live runner:llm→OC 路由(cli-proxy-api,计量通道)/ code→subprocess code_ref / tool→agentgateway。
    都从 state 渲染入参;返回 dict(更新)或标量(写 node.writes/id 字段)。"""
    import subprocess
    import sys as _sys
    import urllib.request

    LLM_BASE = os.environ.get("OC_BRAIN_LLM_BASE_URL", "http://cli-proxy-api:8317").rstrip("/")
    LLM_KEY = os.environ.get("OC_BRAIN_LLM_API_KEY", "local-router-key")
    LLM_MODEL = os.environ.get("OC_WF_LLM_MODEL", "brain-model")

    def _llm_call(prompt, timeout=120):
        req = urllib.request.Request(
            f"{LLM_BASE}/v1/chat/completions",
            data=json.dumps({"model": LLM_MODEL, "messages": [{"role": "user", "content": prompt}]}).encode(),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {LLM_KEY}"},
            method="POST")
        with urllib.request.urlopen(req, timeout=timeout) as r:
            d = json.loads(r.read())
        return ((d.get("choices") or [{}])[0].get("message", {}) or {}).get("content", "").strip()

    def llm_runner(node, state):
        out = _llm_call(render(node.get("prompt", ""), state), timeout=node.get("timeout", 120))
        if node.get("expect_json"):
            try:
                m = re.search(r"\{.*\}", out, re.S)
                return json.loads(m.group(0)) if m else {node.get("writes", node["id"]): out}
            except Exception:
                return {node.get("writes", node["id"]): out}
        return {node.get("writes", node["id"]): out}

    def code_runner(node, state):
        ref = node["code_ref"]
        path = ref if os.path.isabs(ref) else os.path.join(WF_DIR_FALLBACK, ref)
        r = subprocess.run([_sys.executable, path], input=json.dumps(state, ensure_ascii=False),
                           capture_output=True, text=True, timeout=node.get("timeout", 120))
        out = r.stdout.strip()
        try:
            return json.loads(out)
        except Exception:
            return {node.get("writes", node["id"]): out}

    def tool_runner(node, state):
        # 经 agentgateway 调 MCP 工具;OC_GW_URL 未设则报错(回归测试用 stub 不走这)。
        url = os.environ.get("OC_GW_URL", "http://oc-agentgateway:3000/mcp")
        import asyncio
        from mcp import ClientSession
        from mcp.client.streamable_http import streamablehttp_client
        args = {k: (render(v, state) if isinstance(v, str) else v) for k, v in (node.get("args") or {}).items()}

        async def _call():
            async with streamablehttp_client(url) as (rd, wr, _):
                async with ClientSession(rd, wr) as s:
                    await s.initialize()
                    res = await s.call_tool(node["tool_ref"], args)
                    return "".join(getattr(c, "text", "") for c in res.content)
        return {node.get("writes", node["id"]): asyncio.run(_call())}

    def agent_runner(node, state):
        # ADR 0054:把节点派成一张 kanban 卡,委派原生 kanban 异步跑(下层执行/分解层),不自造异步引擎。
        # role→assignee、渲染后 prompt→卡 body;gate:human → 卡 park 在 blocked(HITL,创始人 webui 放行),
        # 既防误触发 dispatcher spawn(spend),又落实 §4a 下游 HITL。board 走 node.board / OC_WF_BOARD / 当前板。
        import hermes_native  # ADR 0033:kanban_db 唯一 import 站点(与 v1 instantiate 同一原语)
        kb = hermes_native.kb()
        body = render(node.get("prompt", ""), state)
        title = render(node.get("title") or node["id"], state)
        board = node.get("board") or os.environ.get("OC_WF_BOARD")
        gate = node.get("gate")
        with kb.connect_closing(board=board) as conn:
            cid = kb.create_task(
                conn, title=title, body=body,
                assignee=node["role"], created_by="workflow-v2",
                skills=node.get("skills"), board=board,
                initial_status="blocked" if gate == "human" else "running",
            )
            if gate == "human":  # 补发 sticky blocked,否则 recompute_ready 会自动放行(同 v1 人闸机制)
                with kb.write_txn(conn):
                    kb._append_event(conn, cid, "blocked", {
                        "reason": f"HITL:创始人 webui 审阅后 Unblock,交 @{node['role']} 拆卡(workflow-v2 agent)",
                        "by": "workflow-v2"})
        return {node.get("writes", node["id"]): {
            "card_id": cid, "assignee": node["role"], "board": board,
            "status": "blocked(HITL)" if gate == "human" else "dispatched"}}

    return {"llm": llm_runner, "code": code_runner, "tool": tool_runner, "agent": agent_runner}


WF_DIR_FALLBACK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # repo root(code_ref 相对锚)

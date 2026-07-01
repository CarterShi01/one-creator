# workflow.yaml —— OC 声明式工作流模板 schema(ADR 0019)

一份 `workflow.yaml` = 可保存、可复用、声明式的【角色 × 步骤顺序 × 依赖边 × 触发】编排模板。
它**先于任何一次运行而存在**;被触发时,经 `workflows/scripts/workflow.py instantiate` 展开成一张
kanban task-DAG(节点→card、依赖→task_links),之后由原生 Hermes dispatcher 单写者执行。

> **真相源永远是这份 yaml(git diff 审阅);webui 看板/Graph 是只读视图。改流程永远改 yaml → PR
> → validator → 下次触发即新拓扑,绝不在运行态改。** 对齐 `roster.yaml`/ADR 的 as-code 治理链。

## 顶层字段

| 字段 | 必填 | 说明 |
|---|---|---|
| `name` | ✓ | 模板名(建议 == 文件名 stem);写进每张卡的 `workflow_template_id`,可在看板按它过滤 |
| `version` | ✓ | 整数版本号;改拓扑就升版 |
| `description` | | 一句话用途 |
| `trigger` | | **仅元数据/备注**;真正注册触发靠 `hermes cron create`(见末尾)。`{type: cron, expr: "..."}` / `{type: manual}` / `{type: event}` |
| `inputs` | | 参数默认值字典;prompt/title 里用 `{{key}}` 引用。实例化时可 `--set key=v` 覆盖 |
| `defaults` | | `{workspace: scratch\|worktree, tenant: <str>}`,作用于所有未单独指定的步骤 |
| `tasks` | ✓ | 步骤列表(见下),非空 |

## 步骤(tasks[])字段

| 字段 | 必填 | 说明 |
|---|---|---|
| `id` | ✓ | 步骤唯一键(模板内);写进卡的 `current_step_key` |
| `role` | ✓ | roster 角色名 → 卡的 `assignee`(role == profile == 路由键)。**必须 ∈ roster** |
| `prompt` | ✓ | 卡正文(原生 `body` 字段);支持 `{{inputs}}` 渲染 |
| `title` | | 卡标题,默认 `<name> · <id>`;支持 `{{inputs}}` |
| `skills` | | 强加载的 skill 列表,**必须 ∈ 已声明能力**(roster 各角色 skills 的并集) |
| `parents` | | 依赖的上游步骤 `id` 列表 → 展开成 task_links 依赖边。无 parents = 起手节点 |
| `gate` | | `human` = HITL 人闸:卡 park 在 **Blocked** 列(sticky),须创始人在 webui 放行 |
| `priority` | | 整数,dispatcher 取卡排序(大优先) |
| `timeout` | | 秒;超时 dispatcher SIGTERM 重排(原生 `max_runtime_seconds`) |
| `workspace` | | `scratch`(默认)/ `worktree`(自动 branch `wf/<name>/<id>`) |

## 状态怎么来(由原生 parents 自动派生,别手设)

- **无 parents 的步骤** → 起手即 `ready`,dispatcher 下一 tick 认领。
- **有 parents 的步骤** → `todo`,被父卡 gate 住;父卡全 `done`/`archived` 时 `recompute_ready` 自动放行。
- **`gate: human`** → 创建即 `blocked` + sticky `blocked` 事件 → `recompute_ready` **不**自动放行;
  创始人在 webui kanban 点 **Unblock**(交角色执行)或直接 **Complete**(人审即放行)后,下游才继续。
- 每次实例化还会建一张**审计 anchor 卡**(`⚙ workflow <name> v<version>`,建后立即 done),其评论
  `[workflow:anchor] {...}` 记 `{name, version, run_id, inputs, steps}` —— 哪份 yaml / 哪版 / 什么参数的留痕。

## 四种形状(validate 须能表达)

```yaml
# ① 线性:a → b → c
tasks:
  - { id: a, role: dev,    prompt: "..." }
  - { id: b, role: qa,     prompt: "...", parents: [a] }
  - { id: c, role: dev,    prompt: "...", parents: [b] }

# ② fan-out / fan-in:root → (w1 ‖ w2) → merge
tasks:
  - { id: root,  role: pm,            prompt: "..." }
  - { id: w1,    role: researcher,    prompt: "...", parents: [root] }
  - { id: w2,    role: data,          prompt: "...", parents: [root] }
  - { id: merge, role: content-writer, prompt: "...", parents: [w1, w2] }

# ③ HITL 人闸
tasks:
  - { id: draft,  role: content-writer, prompt: "..." }
  - { id: review, role: marketing-lead, prompt: "...", parents: [draft], gate: human }
  - { id: ship,   role: social-media,  prompt: "...", parents: [review] }

# ④ 末端确定性动作(交给带集成 skill/MCP 的角色;或将来由 n8n webhook 接走)
tasks:
  - { id: publish, role: social-media, prompt: "把终稿推到飞书群", parents: [review] }
```

## 触发(0 引擎,纯配置)

模板里的 `trigger` 只是备注。真正注册三种触发(都调同一个 instantiate):

```bash
# 手动
python3 workflows/scripts/workflow.py instantiate workflows/<name>.yaml

# 定时(--no-agent = 纯脚本建卡,不烧 token)
hermes cron create --schedule "17 8 * * 1" --no-agent \
  --script "python3 /workspace/one-creator/workflows/scripts/workflow.py instantiate /workspace/one-creator/workflows/<name>.yaml"

# 事件:webhook 命中即跑同一行 instantiate
```

## 校验(漂移即 CI 红)

```bash
python3 workflows/scripts/workflow.py validate --all     # 全量;CI 钩子跑这个
```
硬错(非零退出):缺 name/version/tasks、role∉roster、skill∉已声明能力、parent 悬空、依赖有环、
prompt 引用了未声明的 input。软提示(⚠ 不阻断):name≠文件名、角色平时不带该 skill。

---

# workflow v2 —— state-graph 抽象(nodes: 触发;ADR 待写)

> **向后兼容铁律**:yaml 有 `tasks:` → **v1**(上面那套,骑 kanban 异步 DAG,引擎零改动);
> 有 `nodes:` → **v2**(本段,`workflow_v2.py` 同步图执行器)。现有 workflow 全是 `tasks:`,永不进 v2。
> v2 采用 **LangGraph 的概念**(state+reducer / nodes / edges / conditional_edges / map-fork / checkpoint),
> 但**运行时是 OC 自己的薄同步执行器**(不引 LangGraph 运行时)。节点经**可插拔 runner**(llm/tool/code)执行。

## v2 顶层字段

| 字段 | 说明 |
|---|---|
| `meta` | `{name, description, version, tags}`。**description+tags = LLM 路由面**(workflow as tool 据此路由) |
| `state_schema` | `{fields: [{name, type, reducer?}]}`。贯穿数据。type=str/list/dict/int/bool/float;reducer=overwrite(默认)/append/merge |
| `nodes` | `[{id, kind, ...}]`。kind=`llm`(role+prompt)/`tool`(tool_ref+args)/`code`(code_ref)/`human_approval`/`agent`。`writes`=输出写哪个 state 字段(默认=node id)。`timeout`/`retry` 可选。★OC 扩展:llm 节点带 `role`(映 roster=路由键+最小权限) |
| `agent` 节点 | **ADR 0054:上层业务节点 → 下层 kanban 卡**。`role`(→卡 assignee,∈roster)+ `prompt`(→卡 body,可 `{{state}}`)+ 可选 `skills`/`board`/`gate:human`/`title`。派一张卡、**委派原生 kanban 异步跑**(cto 等 orchestrator 再原生拆成子 DAG),不自造异步引擎。`writes` 得到 `{card_id,assignee,status}`。`gate:human`→卡 park 在 blocked(创始人 webui 放行)。**非终端 agent(有出边)**:派卡后抛 `CardPending` 挂起(checkpoint 记 card_id);卡(及子树)完成 → `try-resume` 取其 summary 灌入 `writes`、推进下游 = **多步 agent DAG**。仍未支持:agent 作 `fork` worker(并行异步扇出)|
| `edges` | `[{from, to}]` 静态边 |
| `conditional_edges` | `[{from, router:{kind, expr?/prompt?/tool_ref?}, cases:{key:target, __default__:target}}]`。router kind=`code_expr`(eval state)/`llm_classifier`(轻 LLM)/`eval_tool`(调工具)出 key → 选 case |
| `forks` | `[{id, kind:map, source_field, worker_node, collect_into}]`。对 state[source_field] 每项跑 worker_node(item 在 `state.__item__`)→ 收进 state[collect_into]。★OC 扩展:fork 带 `id`(图里可寻址) |
| `checkpoint` | `{enabled, at_nodes: [...]|"all"}`。在 at_nodes 后落 state 盘;`run --resume --checkpoint <p>` 从断点带 state 续跑 |

## v2 子命令

```
workflow.py validate <v2.yaml>          # v2 校验(node/edge/fork/router/reducer 合法 + 占位符⊆state)
workflow.py show <v2.yaml>              # 打印图结构(state/nodes/edges/conditional/forks)
workflow.py run <v2.yaml> [--set k=v] [--checkpoint p] [--resume]   # 同步执行,遇 human_approval/非终端 agent 落 cp 退出
workflow.py try-resume <v2.yaml> --checkpoint p [--board b]         # ADR 0054 L3:agent 卡完成→取 summary 自动 resume(watcher/cron 反复调=自动推进)
```

## workflow as tool(进 LLM 路由面)

`workflows/mcp/server.py`(oc-workflows MCP,stdio)把**每个可路由 workflow(trigger event/manual)投成一个独立 typed 工具**
(名=workflow 名,desc=meta.description)→ LLM 按描述一步选中;`run_workflow(name, inputs)`=dispatch 原语/逃生口、
`list_workflows()`=自省。管理面(改/校验)在 `workflows/mcp/ops_server.py`(workflow-ops MCP,workflow-builder 用)。
→ 信息交互官不再 SOUL 硬编码 `instantiate` shell,而是**调 run_workflow 工具**,LLM 据 description/tags 自然路由。

## v2 示例

```yaml
meta: { name: demo, version: 1, description: "分类→扇出/人闸", tags: [content] }
state_schema:
  fields: [{name: kind, type: str}, {name: items, type: list}, {name: results, type: list, reducer: append}]
nodes:
  - { id: classify, kind: code, code_ref: classify.py, writes: kind }
  - { id: per, kind: code, code_ref: one.py }
  - { id: gate, kind: human_approval }
  - { id: finish, kind: llm, role: researcher, prompt: "汇总 {{results}}" }
forks:   [{ id: mapper, kind: map, source_field: items, worker_node: per, collect_into: results }]
conditional_edges:
  - { from: classify, router: {kind: code_expr, expr: "state.kind"}, cases: {batch: mapper, single: gate, __default__: finish} }
edges:   [{from: mapper, to: finish}, {from: gate, to: finish}]
checkpoint: { enabled: true, at_nodes: ["after classify"] }
```

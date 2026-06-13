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
  - { id: w1,    role: market-researcher, prompt: "...", parents: [root] }
  - { id: w2,    role: researcher,    prompt: "...", parents: [root] }
  - { id: merge, role: content-writer, prompt: "...", parents: [w1, w2] }

# ③ HITL 人闸
tasks:
  - { id: draft,  role: content-writer, prompt: "..." }
  - { id: review, role: marketing-lead, prompt: "...", parents: [draft], gate: human }
  - { id: ship,   role: chief-of-staff, prompt: "...", parents: [review] }

# ④ 末端确定性动作(交给带集成 skill/MCP 的角色;或将来由 n8n webhook 接走)
tasks:
  - { id: publish, role: chief-of-staff, prompt: "把终稿推到飞书群", parents: [review] }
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

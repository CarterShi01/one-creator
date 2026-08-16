---
description: "调用 OC 常驻 Agent:把自然语言问题经 Brain MCP 中继给 Hermes Provider;本地手册只是隐藏兜底"
argument-hint: "[自然语言问题]"
oc:
  schema: oc.entrypoint/1
  ref: entrypoint://oc/brain
  requirements:
    profiles: []
    operations:
    - application://agent/operation/agent-run-start
    - application://agent/operation/agent-run-observe
    - application://agent/operation/agent-run-cancel
    - application://agent/operation/agent-run-approve
    - application://agent/operation/agent-run-clarify
    - application://agent/operation/agent-run-message
    resources: []
# surfaces 退役(flat-artifact-kinds):投哪些手 = capability catalog hand label + capability-matrix。
---

# /brain — 问 OC

本命令现在对齐 oc-cockpit 的 Action tab bot:用户在手里没有按钮可点,但可以用 prompt
列出 action,也可以直接把一句问题交给后台 Hermes。**默认路径不是本地手册,而是后台问答通天窗。**

## 用户心智

用户只需要记一个形状:

```text
/brain <你想问 OC 的话>
```

不要把 `actions` / `guide` / `model` / `flow` 设计成用户必须学习的二级命令。它们只是实现层的
自然语言意图识别与旧习惯兼容:用户问“你能做什么”,就列 action;用户问“OC 怎么工作”,就讲 guide;
用户直接问业务/系统问题,就转 Hermes。

## 路由规则

按 `$ARGUMENTS` 的自然语言意图判断:

| 用户表达 | 行为 |
|---|---|
| 空 | 不起 run。用一句话提示“直接问我即可”,并给 2-3 个自然语言例子。 |
| “你能做什么 / 有哪些动作 / action tab 有什么” | 列 oc-cockpit ActionFlow 目录里 `runtime: "hermes"` 的后台 action。 |
| “解释 OC / 怎么用 OC / brain 是什么 / do next learn 怎么配合” | 本地渲染 OC 上手 guide,不调后台。 |
| “用 idea 论证 … / 按上浮结论流程 …” | 找到对应 ActionFlow,把该 flow 的 `prompt` + 用户补充文本一起发给后台 Hermes。 |
| 其它任意文本 | 作为问题发给后台 Hermes。 |

## 默认常驻 Agent 流程

1. 只要命中“其它任意文本”,就调用 `agent_run_start`。
2. `message` 必须包含用户原文、当前工作目录、当前项目 slug(能读到才写)、以及一句来源标记:`source=/brain cli ephemeral`。
3. `workspace` 传当前 repo/workspace 路径;`session_id` 默认不传,除非用户显式提供要续的后台 run。
4. 不调用 `session_create` / `session_append_turn`,不保存聊天记录。这个对话只活在当前手 session 与后台 run 生命周期里。
5. 随后循环调用 `agent_run_observe(run_id,cursor)`。把 `message.delta` / `token.delta` 流式展示给用户;tool 事件压成简短工具卡;终态 `run.completed|done` 后停止。
6. Gateway 不可达、未配置、401、run failed 时必须明说具体失败,**不得用本地文档或当前模型假装 Hermes 已回答**。
7. 用户说“停/取消/abort”时调用 `agent_run_cancel(run_id)`;如果 cancel 工具不可用,明说只能停止本地等待。

## HITL 交互

`/brain` 与 oc-cockpit Action bot 对齐,所以后台 run 中出现的人在环事件要原样处理:

| 事件 | CLI 行为 |
|---|---|
| `approval.requested` | 展示 action、reason、effect 和本次事件实际提供的**全部 choices**，收用户选择后调 `agent_run_approve`；CLI 不自行增加或删减 `always` 等选项。 |
| `clarify.requested` | 展示问题、任意数量选项、推荐项与原因；允许选择既有项或按 input mode 输入“其他”答案，再调 `agent_run_clarify`。 |
| 用户插话 | 如果是在纠偏当前 run,调 `agent_run_message(mode="steer")`;如果是追加要求,调 `agent_run_message(mode="queue")`。 |

这些 HITL 是后台 run 的即时交互。runner L3 上浮到 board 的长期 pending 仍走 `/next` / cockpit 的
`work_pending` + `work_respond`,不要在 `/brain` 里自己扫卡或自建第二套 pending 状态。

## Action 列表

CLI 没有 oc-cockpit 的显式按钮,所以当用户自然语言询问“能做什么”时,要把可用后台 action
列成 prompt 菜单:

1. 优先读取 `cockpit/contract/action-flow.ts` 里的 `ACTION_FLOW_CATALOG`。
2. 只列 `runtime: "hermes"` 且当前用户可见的 flow;本地无法判断 principal 时,标注“可见性以 cockpit/panel 为准”。
3. 每条列 `id`、`label`、`when`、主要出口(`commits`)。
4. 用户说“用 idea.appraise …”或“用 idea 论证 …”时,把该 flow 的 `prompt` 放在用户输入前面发给 `agent_run_start`。
5. 不在 CLI 发明新 action、不运行时注册 action。ActionFlow 目录仍是 cockpit contract 的静态闭集。

当前仓里至少要能识别这些后台 action(不要背死,以目录为准):

| id | label | 什么时候用 |
|---|---|---|
| `idea.appraise` | idea 论证 | 判断一个想法是否值得占注意力;结论可能是立项、拆 WorkItem,也可能是明确不做。 |
| `notebook.deposit` | 上浮结论 | 把刚完成判断里的教训起草成未来可检索的 notebook 结论,但最终落盘仍经人工确认。 |

## 本地 Guide

本地 guide 是旧“脑速览 / 上手指引”的保留能力,但不要当成用户命令树宣传。用户用自然语言问
“OC 怎么工作 / do next learn 怎么配合 / persona 是什么”时再渲染对应段落。它只解释系统,
不代表默认 `/brain` 的行为。

### 总览

OC 的心智模型是:**一个控制中心、多只可换的 Hand、领域拥有的业务真相、复利的 Memory**。
Brain MCP 负责认证、用例编排与单写边界；Claude Code、Codex、Hermes 是平级 Hand。Hermes 额外常驻，
通过 Gateway 承接外部事件、cron 和临时 Agent Run，但不拥有 WorkItem、Card/DAG 或 OC Memory。

四个入口:

| 命令 | 干什么 |
|---|---|
| `/do` | 把一句意图变成可推进的 WorkItem/Card DAG,点头后落板并在当前 session 立即推进。 |
| `/next` | 系统到人的 inbox:进度、HITL、验收、接手、当前该干的人工卡。 |
| `/learn` | 把 session 里会改变未来做法的经验起草成 team/project/resource draft,进人工晋级。 |
| `/brain` | 问后台 Hermes;需要上手说明时直接问“OC 怎么用 / do next learn 怎么配合”。 |

### `flow`

`/do` 是人到系统的一键入口:用户说目标,系统规划 team、拆 WorkItem/Card、展示并行 DAG 与需要人的决策,
用户确认后落后台并开始推进。`/next` 是系统到人的收件箱:同一处查看当前进度、runner 上浮的 approval /
clarification / design choice、验收、接手与轮到自己的人工卡。

### `team`

团队真相来自 roster 与 team resources。用户不该先学一组团队子命令;需要角色、能力、资源时,
它们应融进 `/do` 的规划与 `/next` 的待人项里。要查团队现状优先读 `team://surface/{project}` /
`team://roster` / `team://resources/{project}/{hand}`;需要条件查询时再用 `team_surface` /
`team_roster` / `team_resources`,但不要把它们暴露成用户必须记住的命令树。

### 装备 / 能力

装备推荐也不要做成用户要背的子命令。需要补 skill、工具、角色或临时能力时,它应该在 `/do`
的同一条流程里随目标一起摊开:先说明为什么需要,用户确认后再装到当前手的原生位置。
用户不用先执行 `/team equip` 或 `/brain equip`;自然语言问“这件事还缺什么能力”即可。

### `learn`

`/learn` 不是直接写 skill。它先判断学习应该落到哪一层:项目 memory、项目 docs/resource、共享 resource、
team resource draft,或少量全局 memory。skill 只是资源类型之一。进入 team 资源中心的改动先是 draft,
经 `/next` / cockpit 晋级后才成为真相源。

### `memory` / `notebook`

memory 是热记忆:偏好、约定、近期教训;枚举面走 Memory owner Resources,搜索仍用 `recall_memory`。
notebook 是冷知识库:跨项目沉淀的结论,已知正文读 `notebook://{path}`,搜索仍用
`recall_notebook`;也可在 SilverBullet 编辑。正文地址、端口以 `docs/remote-access.md` 为准。

### `adr`

重要架构决策落 `docs/adr/NNNN-*.md`;日常现状优先看 `docs/design/`。ADR 是决策档案,
不是每次推理都要吞进去的长上下文。

### `profiles`

一级 profile 是可投影到不同 Hand 的职责定义；Hermes profile 是其中一种运行时物化，典型如
`team-builder`(团队建设/资源治理)与 `oc-revolution`(系统演进)。live 列表以 `team://roster` 或
`team/core/roster.yaml` 里 `division: meta` 为准;
需要按 division 查询时用 `team_roster`。

### `persona`

你能调什么取决于 persona surface。hand 面仍保护执行路径失明:不随手看整板、不直接改控制结构、
不做议事。但 hand 面现在拥有 `agent_run_start/observe/cancel` 作为 `/brain` 的常驻 Agent 中继通道,
并拥有 `agent_run_status/approve/clarify/message` 用来回答 HITL。区别是:
`/brain` 处理当前临时 backend run;`/next` 处理 board 上的 pending inbox。

### `tools`

展示工具时必须从当前已加载工具面读,不要背旧数字。按组解释即可:work 执行/对账、learn 回流、
recall 只读查、team 只读咨询、WorkItem intake、team_commit 规划、非顺利路径、HITL/respond、
agent relay。缺什么先解释 persona 或部署未物化,不要臆造。

## 边界

- `/brain` 可以让常驻 Hermes Provider 回答/执行一个临时 run,但它不是持久任务入口。需要落 WorkItem/DAG → `/do`。
- `/brain` 不保存聊天历史。需要持久化结论 → `/learn`;需要持久任务进度 → board / `/next`。
- 用户问“你能做什么”时只列既有 ActionFlow,不创建新 flow。
- 用户问“OC 怎么用”时可渲染本地 guide;默认问题回答必须走后台 Hermes。`actions` / `guide`
  这类词只作为兼容别名,不要当成用户必须学习的二级命令。

---
doc: design
title: "Automation：中控席位、说明书与处理记录"
status: current
summary: "Automation 只拥有三样记录：用户把哪个 Agent 连接指定为中控、中控行事的说明书、每条消息的处理记录。消息归 Message，执行归 Work；OC 不带模型、不跑循环。"
canon_ref: modules
last_reconciled: "2026-11-15"
owns: [automation]
---

# Automation

术语索引：[owner Module](../glossary.md#owner-module)、[principal](../glossary.md#principal)、
[Application](../glossary.md#application)、[Role](../glossary.md#role)。

用户可以把自己的一个常驻 Agent 指定为**中控**：它读进到 OC 的每件事，挑要紧的告诉用户，把活派给干活的 Agent，
把用户的回答转给在等的任务。OC 没有模型，也不主动找任何 Agent；中控的循环跑在用户自己的 Agent 里。
OC 提供它缺的那一半：状态、记忆、任务队列、收件箱和任务对人可见。

## 拥有什么

| 记录 | 表 | 内容 |
|---|---|---|
| 席位 | `automation_seat` | 每人至多一个；绑定到一个 Agent 连接的 `client_id`；值守或暂停；最近一次签到 |
| 说明书 | `automation_definition` | 方向、怎么跟我说话、其他约定、自主程度、类型列表；每次保存一个不可变版本 |
| 处理记录 | `automation_decision` | 针对一条消息或一个任务的一次处理：结果、类型、理由、任务、处理者、说明书版本、强度与人的原话 |

不拥有：消息的生命周期（Message）、任务与租约（Work）、通知送达（Notifications）、Agent 会话。
Automation 经 `MessageApplication` 和 Work 的公开接口读取与写入，反向没有依赖。

## 每条消息在等谁

不单独存储，由消息状态、最后一条处理记录和席位状态算出，且只有一个答案
（`oc_app/modules/automation/router/domain/model.py` 的 `waiting_on`）：

| 结果 | 条件 |
|---|---|
| 已结束 | 消息已解决、已撤回或已确认；或它只是一条按类型「只记录」的更新 |
| 等你 | 处理记录要求用户确认；或是需要行动的消息；或中控已转达但用户还没读 |
| 执行中 | 最后一条记录是建任务或并入任务，且该任务未结束 |
| 等中控 | 还没有处理记录，中控在值守，消息不是紧急的，且到达不满 10 分钟 |

中控超过 30 分钟没签到视为失联。没有中控、中控暂停或失联时，「等中控」不会出现，一切回到用户。

## 类型

说明书里的类型决定一条消息怎么处理：只记录、告诉我、先问我、自动建任务。类型可以列出固定来源
（消息类型名），这些消息不经判断直接归类；其余由中控按类型的一句话说明判断。
内置七个：等我回答、执行受阻、任务动态、资料变更、系统告警、外部消息、未分类。未分类是兜底，不能删除。

## 中控的入口

MCP 根角色 `automation`：

- 对所有连接：读自己的消息并记录处置（`list-messages`、`get-message`、`mark-message-read`、`snooze-message`、
  `acknowledge-message`），以及动作 `automation/review`。
- 子角色 `automation/router`，九个工具，只应答持有席位的连接：`check-in`、`inbox`、`decide`、`open-work`、
  `status`、`relay-answer`、`control`、`recall`、`definition`。

**限权**在认证时完成：持有席位的连接被加上上限，只能看到 `automation` 这一棵角色树，也不能使用普通 HTTP 路由。
席位是服务端记录，客户端无法自己声称。中控没有任何工具能改项目、团队或文件，也不能领任务。

**宿主强制**的三条（不靠提示词）：没人明确要求的建任务，只在自主程度为「自动处理」且消息类型为「自动建任务」时允许；
源头是外部内容的任务，否则建成手动任务并等用户确认；每天最多新建 50 个任务。
OC 无法验证"用户明确说了"是否属实，因为那句话发生在中控的聊天里；靠限权、上限和全程留痕兜住。

## 人的入口

| 路由 | 作用 |
|---|---|
| `GET /v1/attention` | 等用户处理的条目，和各模块的两个数：等你几条、未看改动几条 |
| `GET /v1/automation/overview` | 席位、值守状态、当前说明书、三个数、可选为中控的连接 |
| `GET /v1/automation/messages`、`/message` | 带类型、在等谁和处理记录的消息 |
| `POST /v1/automation/seat`、`/seat/state`、`/seat/remove` | 指定、暂停、取消中控；只有登录的人可以 |
| `GET/POST /v1/automation/definition`、`/definitions`、`/definition/restore` | 读、存、历史、恢复说明书 |
| `POST /v1/automation/work/confirm` | 确认或放弃一个等确认的任务 |
| `POST /v1/automation/seen` | 用户看过某个项目、任务或团队：结束它的"有改动"提示 |
| `GET /v1/automation/task-origin` | 一个任务是怎么来的 |

## 资料变更与叫醒

- `oc_app/modules/automation/inbox/adapters/change_notices.py`：项目、团队、任务内容被 Agent 连接写入后，给该 Agent 的所有者发一条
  低优先级的变更消息；同一对象在用户看过之前只保留一条。租约心跳和进展汇报不算，用户自己的修改不算。
- `RouterWakeGate`：新消息仍经已有的通知适配器送给 Agent；中控值守时，在它上次签到之后只叫一次。
  叫醒不带消息正文。

## 边界

- Resident（Agent 自述的定时与连接）是独立模块；界面上它的定时页在「自动化 › 定时」。
- Information 拥有外部事件的判断阶段和处理器端口；Automation 只收到它发来的消息。
- 收件人：变更消息发给写入的 Agent 的所有者，其余确定性生产者发给部署指定的一个人。多人共用一个 OC 时的分发规则不在本模块。
- 中控值守时，系统通知和浏览器推送照常立即发出，不按"先等中控"延后。

代码锚点：`oc_app/modules/automation/router/application/service.py:1`、
`oc_app/modules/automation/router/domain/model.py:1`、`oc_app/capabilities/automation/router.py:1`、
`oc_app/bootstrap/authentication.py:1`、`oc_app/modules/automation/inbox/adapters/change_notices.py:1`。

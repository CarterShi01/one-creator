---
doc: design
title: "Automation：收件箱、中控、定时、投递、外部事件与上报"
status: current
summary: "Automation 是一个模块六个组件：inbox（消息）、router（中控）、schedules（定时）、delivery（推送与唤醒）、sources（外部事件）、reports（Agent 上报）；别的模块只经 MessageSink 写消息，执行归 Work；OC 不带模型，不为定时设计时器。托管（驾驶本机 Agent）不在本模块，在桌面应用的托管组件里。"
canon_ref: modules
last_reconciled: "2026-11-24"
owns: [automation]
---

# Automation

术语索引：[owner Module](../glossary.md#owner-module)、[principal](../glossary.md#principal)、
[Application](../glossary.md#application)、[Role](../glossary.md#role)、[Skill](../glossary.md#skill)。

自动化有两条线。**托管**：OC 桌面应用里的托管组件在用户电脑上经 Agent Client Protocol（ACP）启动并驾驶已安装的编码 Agent，
经租约领任务（见 [Work](work.md) 与 `hosting/README.md`）；它不属于本模块。**中控**：用户自己的常驻 Agent 经 MCP 自己连进来取事情，
是本模块的 router 组件。两条线只共用 OC 这份状态：消息、任务、租约、定时。

用户可以把自己的一个常驻 Agent 指定为**中控**：它读进到 OC 的每件事，挑要紧的告诉用户，把活派给干活的 Agent，
把用户的回答转给在等的任务。OC 没有模型，也不主动找任何 Agent；中控的循环跑在用户自己的 Agent 里。
OC 提供它缺的那一半：状态、记忆、任务队列、收件箱和任务对人可见。

## 六个组件

Automation 是 `oc_app/modules/automation` 下的一个模块，按组件分子包，每个组件内部再分层：

| 组件 | 拥有的事实 | 详细说明 |
|---|---|---|
| `inbox` | 消息、处置、命令回执、消息类型目录；Agent 写入后的资料变更消息 | [收件箱](message.md) |
| `router` | 中控席位、说明书、处理记录、在等谁、铃铛与红点、唤醒节流、推送延后、同意页上的席位意向 | 本页 |
| `schedules` | 用户自己的定时与每个到点格子的结果 | 本页「定时」 |
| `delivery` | 浏览器推送订阅与发送、Agent 唤醒通道、唤醒插件装配 | 本页「资料变更与叫醒」 |
| `sources` | 外部事件、分诊记录、outbox 投递、连接目录；收到外部事件时发给调用方的一条消息 | [外部事件](information.md) |
| `reports` | Agent 上报的 Provider 观测、定时定义与运行 | [实例运营与上报](governance.md) |

依赖只有一个方向：router 经 `assembly.py` 注入的函数读收件箱，并实现 delivery 定义的唤醒闸端口 `WakeGate`；
delivery 只用消息视图的形状；sources 像任何外部生产者一样经 `MessageSink` 写消息；reports 不依赖其他组件，
结果 ref 的校验由组装时注入。router 与 schedules 互不 import：router 经 `assembly.py` 注入的 `Schedules` 端口结算与读写定时。
`automation.api` 是叶子，只有两样给别的模块用：生产者端口 `MessageSink`
（publish / resolve / withdraw / open_for / open）与 `AutomationModule.is_router_connection`。
Work 的派发提示、项目资料、想法排序、系统健康消息等生产者都只依赖 `MessageSink`。
`oc_app.tests.check_automation` 核对组件之间的 import 方向。

## 中控的三样记录

| 记录 | 表 | 内容 |
|---|---|---|
| 席位 | `automation_seat` | 每人至多一个；绑定到一个 Agent 连接的 `client_id`；值守或暂停；最近六次签到（算出间隔）；延后的推送 |
| 意向 | `automation_seat_intent` | 本人复制接入那句话时写下，30 分钟内有效；同意页读一次，让「当我的中控」默认选中 |
| 说明书 | `automation_definition` | 方向、怎么跟我说话、其他约定、自主程度、类型列表；每次保存一个不可变版本 |
| 处理记录 | `automation_decision` | 针对一条消息或一个任务的一次处理：结果、类型、理由、任务、处理者、说明书版本、强度与人的原话 |

router 不拥有消息的生命周期（inbox）、任务与租约（Work）、通知送达（delivery）、Agent 会话（Agent）。
它经收件箱与 Work 的公开接口读取与写入，反向没有依赖。

## 每条消息在等谁

不单独存储，由消息状态、最后一条处理记录和席位状态算出，且只有一个答案
（`oc_app/modules/automation/router/domain/model.py` 的 `waiting_on`）：

| 结果 | 条件 |
|---|---|
| 已结束 | 消息已解决、已撤回或已确认；或它只是一条按类型「只记录」的更新 |
| 等你 | 处理记录要求用户确认；或是需要行动的消息；或中控已转达但用户还没读 |
| 执行中 | 最后一条记录是建任务或并入任务，且该任务未结束 |
| 等中控 | 还没有处理记录，中控在值守，消息不是紧急的，且到达不满 10 分钟 |

中控超过 30 分钟没签到视为失联。最近签到间隔的中位数超过 10 分钟视为「来得慢」，此时也不出现「等中控」。
健康状态共六个：没有、等它第一次来、正在值守、来得慢、没有来、已暂停。没有中控、中控暂停、来得慢或失联时，一切回到用户。

## 接入中控

一句话加一次同意。本人在中控页选一个 Agent、复制那句话（`POST /v1/automation/seat/intent` 同时记下意向），
那句话按 Agent 目录（`hands/adapters/directory.json`）写全三件事：加 MCP 地址并登录、签到、在 Agent 自己那边建一个每 5 分钟运行的定时。
浏览器同意页（`oc_app/http_api/oauth.py`）多两样：「这是哪个 Agent」（记在 OAuth 客户端上，名册用它显示种类）与「让它做什么：干活 / 当我的中控」。
选后者即设席位；登记这一步不再需要。已接入的 Agent 仍可在中控页「设为中控」，之后只给它值守那句话。

## 定时

定时是用户自己的数据：做什么、何时（每天、每周、每隔、一次；每隔不短于 15 分钟）、在哪个项目、到点后直接做还是先问我。
表 `automation_schedule` 与 `automation_schedule_run`（主键是定时加到点格子，结算幂等）。

OC 不为定时设计时器。到点的格子在三个已有请求里结算：托管电脑的 `work/claim/next-task`（带 machine 时）、中控的 `check-in`、
本人的 `GET /v1/attention`。三者都不来就什么都不发生；更早漏掉的格子记为「错过」，不补跑。
直接做：建一个托管任务（幂等键是定时加格子）；先问我：发一条 `automation.schedule.due` 消息，本人或中控（带原话）选现在做或这次跳过。
每条定时每天最多建 24 个任务，不占中控每天 50 个的额度。Agent 那边自己的定时仍由 reports 只读记录，在同一页另列。

## 类型

说明书里的类型决定一条消息怎么处理：只记录、告诉我、先问我、自动建任务。类型可以列出固定来源
（消息类型名），这些消息不经判断直接归类；其余由中控按类型的一句话说明判断。
内置七个：等我回答、执行受阻、任务动态、资料变更、系统告警、外部消息、未分类。未分类是兜底，不能删除。

## 中控的入口

MCP 根角色 `automation`：

- 子角色 `automation/inbox`，对所有连接：读自己的消息并记录处置（`list-messages`、`get-message`、`mark-message-read`、
  `snooze-message`、`acknowledge-message`）；根上的动作 `automation/review` 带用户处理等他的事。
- 子角色 `automation/router`，十二个工具，只应答持有席位的连接：`check-in`、`inbox`、`decide`、`open-work`、
  `status`、`relay-answer`、`control`、`recall`、`definition`、`schedules`、`set-schedule`、`start-schedule`。
  改定时必须带用户原话；角色说明要求中控在自己那边建每 5 分钟的定时来签到。
- 子角色 `automation/sources`（外部事件的列、读、接纳、分诊与排队投递）与 `automation/reports`
  （`manifest`，以及 `providers`、`definitions`、`runs` 三组上报），给接入外部事件或上报定时的 Agent。
- 根上的 Skill `automation/personal-assistant`：个人助理的做法，由用户自己的 Agent 执行，OC 不为它连接任何个人工具。

**限权**在认证时完成：持有席位的连接被加上上限，只能看到 `automation/inbox`、`automation/router` 与
`automation/review` 三个精确路径（`ROUTER_SURFACE`），看不到外部事件、上报和个人助理，也不能使用普通 HTTP 路由。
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
| `POST /v1/automation/seat/intent` | 本人复制了接入那句话：下一个同意的连接可以当中控 |
| `GET /v1/automation/schedules`、`/schedule` | 定时列表（含过去一天错过几次、有没有托管电脑在线、中控状态）与单条的最近结果 |
| `POST /v1/automation/schedule`、`/schedule/state`、`/schedule/remove`、`/schedule/run-now`、`/schedule/answer` | 新建或修改、暂停或恢复、删除、立即做一次、回答「先问我」 |

消息列表里能当场回答的条目带 `answer`：Agent 的提问、托管会话的权限确认（允许一次 / 这个任务里始终允许 / 拒绝，
经 `POST /v1/work/lease/answer` 回答）、到点的「先问我」定时。权限确认只带工具种类与一行标题，不带会话内容。

## 资料变更与叫醒

- `oc_app/modules/automation/inbox/adapters/change_notices.py`：项目、团队、任务内容被 Agent 连接写入后，给该 Agent 的所有者发一条
  低优先级的变更消息；同一对象在用户看过之前只保留一条。租约心跳和进展汇报不算，用户自己的修改不算。
- delivery 的扇出：新消息先发浏览器推送，再经 Agent 唤醒通道送给 Agent；router 的 `RouterWakeGate` 让中控值守时
  在它上次签到之后只叫一次。叫醒不带消息正文，只让 Agent 打开 `automation/inbox`。唤醒插件由
  `OC_AGENT_NOTIFICATION_PLUGIN` 加载，插件用 `oc_app.modules.automation.delivery.api` 的类型；
  `oc_app/modules/notifications.py` 为旧 import 路径保留同名类型。

## 边界

- reports 只保存 Agent 报上来的定时与 Provider，不运行任何日程；界面上它是「自动化 › 定时」。
- sources 拥有外部事件的判断阶段和处理器端口；收件箱只收到它发来的那一条消息。
- 收件人：变更消息发给写入的 Agent 的所有者，其余确定性生产者发给部署指定的一个人。多人共用一个 OC 时的分发规则不在本模块。
- 中控正在值守（不含来得慢）时，非紧急消息的浏览器推送先由 `RouterPushGate` 记在席位上，10 分钟后仍没有处理记录才推；
  中控离开值守时立即补推。释放由服务进程里已有的派发清扫顺带执行。紧急消息与铃铛、红点始终即时。

代码锚点：`oc_app/modules/automation/schedules/application/service.py:1`、`oc_app/modules/automation/schedules/domain/model.py:1`、
`oc_app/modules/automation/router/application/wake.py:1`、`oc_app/http_api/oauth.py:1`、`hands/adapters/directory.py:1`、
`oc_app/modules/automation/assembly.py:1`、`oc_app/modules/automation/api/producer.py:1`、
`oc_app/modules/automation/router/application/service.py:1`、
`oc_app/modules/automation/router/domain/model.py:1`、`oc_app/capabilities/automation/router.py:1`、
`oc_app/bootstrap/authentication.py:1`、`oc_app/modules/automation/inbox/adapters/change_notices.py:1`、
`oc_app/modules/automation/delivery/application/fanout.py:1`、`oc_app/tests/check_automation.py:1`。

---
id: "0161"
title: "自动化成为第五个一级资源：用户指定一个常驻 Agent 做中控，消息降为它的收件箱；OC 仍不带模型、不跑循环"
status: accepted
date: 2026-11-15
decision: "新增 automation 模块，取代 message 成为第五个一级资源（agent、project、team、work、automation）。它只拥有三样记录：中控席位（用户把自己的哪个 Agent 连接指定为中控）、说明书（中控行事的依据，带版本）和处理记录（每条消息被谁、依据哪一版、怎样处理）。消息的存储仍归 Message 模块，执行仍归 Work；Automation 只经它们的公开接口读取。被指定为中控的连接在认证后被限制在 automation 这一棵角色树内，并且不能使用普通 HTTP 路由。前端删除「消息」一级导航，新增「自动化」（中控、消息、执行、定时），首页改为项目；等用户处理的事汇总到页头的铃铛，并在各模块的导航项上显示红点。没有中控或中控失联时，所有事项回到用户本人。"
why: "「消息」页混着收件箱、外部事件和方向三种东西，定位不清。真正的需求是：用户只和一个常驻 Agent 聊，由它盯着所有事并把活派给干活的 Agent。DeepSeek Harness 团队的 Super-agent 设计把这件事拆成常驻的 Router 和隔离的 Worker，并把长期记忆、脱离会话后的人机界面列为未解问题。OC 没有模型，不能当 Router；但状态、记忆、任务队列、收件箱和任务对人可见，正是 OC 已有的东西。所以 Router 的循环交给用户自己的 Agent，OC 提供它缺的那一半，并解决 DeepSeek 不用解决的两件事：怎么限制一个别人家的 Agent，怎么在它不来的时候不漏事。"
deciders: [founder, architect]
tags: [automation, router, message, mcp, navigation, attention, agent]
project: "one-creator"
depends_on: ["0142", "0154", "0155", "0158"]
related_to: ["0133", "0156"]
design_refs: ["20-modules/automation"]
supersedes: null
superseded_by: null
---

# 0161. 自动化、中控席位与消息

## 决策

1. **五个一级资源**改为 `agent`、`project`、`team`、`work`、`automation`。`message` 不再是一级资源，
   修订 [0158](0158-actions-belong-to-the-module-that-owns-the-resource.md) 的第 1 条。
2. **Automation 只拥有三样记录**（`oc_app/modules/automation`）：
   - **席位** `automation_seat`：每人至多一个，绑定到一个 Agent 连接（凭据的 `client_id`）。
   - **说明书** `automation_definition`：方向、怎么跟我说话、其他约定、自主程度、类型列表；每次保存一个不可变版本。
   - **处理记录** `automation_decision`：结果（转达、建任务、并入任务、只记录、不处理）、类型、理由、
     产生的任务、处理者、依据的说明书版本、强度（人明确说的或推断的）及人的原话。
3. **依赖方向**：`automation → message / work`，反向不依赖。Message 的代码不搬，生产者仍只依赖 `MessageSink`。
4. **每条消息只在等一个对象**，由确定规则算出，不单独存储：等你、等中控、执行中、已结束。
   中控值守时，非紧急的新消息先等中控，超过 10 分钟没处理回到用户；中控超过 30 分钟没签到视为失联，
   它名下的一切回到用户。紧急消息从不等中控。
5. **中控的身份与限权**：
   - 所有凭据仍以其所有者的身份行事。席位是服务端记录，不是令牌里由客户端决定的声明。
   - 认证之后，持有席位的连接被加上上限 `contexture_select = ["automation"]`
     （`bootstrap/authentication.py` 的 `RouterCeilingVerifier`），沿用已有的上限机制。
   - 带上限的凭据不能进入普通 HTTP 路由（`platform/http/authentication.py`）。
   - `automation/router` 下的九个工具只应答持有席位的那个连接：`check-in`、`inbox`、`decide`、`open-work`、
     `status`、`relay-answer`、`control`、`recall`、`definition`。其中没有任何工具能改项目、团队或文件，也不能领任务。
   - Work 的回答与控制记录多了 `via`：经哪个 Agent 连接。中控代答与本人回答从此可以区分。
6. **宿主强制、不靠提示词的三条**：
   - 推断强度（没人明确要求）的建任务，只有在自主程度为「自动处理」且该消息的类型标为「自动建任务」时才允许。
   - 源头是外部内容的任务，除非满足上一条，否则建成手动任务并等用户在 OC 里确认后才派发。
   - 中控每天最多新建 50 个任务。
7. **OC 仍不带模型、不跑循环**（延续 [0154](0154-agents-claim-tasks-over-mcp-with-leases-and-wake-through-messages.md)）。
   中控自己来调用；OC 只在新消息产生时经已有的通知适配器叫它，并且在它上次签到之后只叫一次。
8. **资料变更是一种消息**：项目、团队、任务内容被 **Agent 连接**写入后，给该 Agent 的所有者发一条低优先级的
   `project.change` / `team.change` / `work.change`，同一对象在用户看过之前只保留一条；用户打开该对象时结束它。
   租约心跳和进展汇报不算。用户自己在界面上的修改不通知自己。
9. **外部事件进入同一个收件箱**：Information 每收到一个新事件，发一条 `information.event.received` 消息。
   Information 的 `process` 操作与 `POST /v1/information/process` 删除（处理器从未接入）。
10. **界面**：
    - 导航为 Agent · 项目 · 团队 · 工作 · 自动化 · 系统；首页是项目。
    - 自动化四页：中控、消息、执行（合并原 Agent › 运行、工作 › 任务派发、Agent › 自动驾驶）、定时（原 Agent › 自动化）。
    - 页头铃铛显示等用户处理的条数，每行直接到办事的地方；导航项上带数字的红点表示有事等你，
      不带数字的小点表示有未看过的 Agent 改动。数据来自 `GET /v1/attention`。
    - 旧地址全部重定向到新位置。
11. **清理**：四个已退役的 `automation.prefect` 消息类型从目录删除；`retired.drop.v1` 迁移删除 OC 自己跑自动化时期的
    五张表（`task_session_binding`、`automation_attempt_binding`、`automation_runner`、`automation_lane`、
    `project_automation_policy`）。owner 确认这些数据可以丢弃。

## 与设计稿的差别

设计稿 `docs/briefs/automation-hub-design.md` 写的是终态。本次落地时做了三处收窄，原因都是"搬动只有风险、没有用户价值"：

- **Resident 没有并入 Automation。** 它的 MCP 路径 `resident/*` 和 HTTP 路径不变；界面上它的定时页归到了「自动化 › 定时」。
- **Information 的判断阶段和处理器端口还在。** 只删了从未可用的 `process`。连接目录仍依赖处理器的身份信息。
- **「外部 Agent」仍是 Agent 下的一个子页**，没有并进「Agent 与连接」。

## 影响

- 已连接的 Agent 不用重连：`message/*` 的五个工具改为 `automation/*`，说明文字指向新路径。
- 已有实例升级时，种子图少了 7 个节点、多了 17 个，走现有的核心迁移。
- [0133](0133-information-hermes-officer-and-message-surface.md) 中"外部消息是消息页的一个标签""由 Officer 判断"两点不再成立：
  外部消息是一种类型，判断由中控按说明书做。
- [0142](0142-principal-message-domain-and-session-pull-only-processing.md) 的消息域不变；变的只是它不再是一级资源，
  以及多了「在等谁」这一层解释。

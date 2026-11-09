---
id: "0154"
title: "Agent 经 MCP 领任务并持租约执行，唤醒复用 Message；Omnigent 退出"
status: proposed
date: 2026-11-09
decision: "OC 到 Agent 的反向连接不再通过安装在用户机器上的 Host 控制会话，而是由 Agent 经已有的 MCP 连接向 OC 领取 Task。Work 为每个 Task 维护至多一份未结束的执行租约：领取时发放一次性令牌，之后的汇报、提问、提交都凭令牌进行；每次调用续租并返回人的当前指令（继续、暂停、等待、停止）；不续租则到期回收并重新派发，连续过期后阻塞并通知人。自动 Task 的完成由「持有有效租约且通过现有的 findings 与 acceptance 证据判定」决定。唤醒 Agent 不新建通道：OC 提交一条持久 Message，由现有通知适配器送达；没有唤醒通道的 Agent 用自己的定时任务来领，都没有时提醒用户本人。Omnigent、Host、受管会话与执行现场工作台全部退出，不保留可选兼容包；Prefect 在自动执行改道后作为独立任务退役。切换前新旧路径并存，发放自动 Task 由 OC_WORK_PULL_DISPATCH 控制且默认关闭；切换须先在测试部署机通过验证实验。"
why: "Host 只能管理由 OC 启动的本地命令行 Agent 会话：用户自己打开的会话、云端个人 Agent 和办公 Agent 都没有可供接管的会话接口，而后两类正是大众用户的主要工具。它还要求在每台机器安装并维护一套运行时，Windows 上是降级模式，上游是单一厂商的 Alpha 版本并需要 OC 携带 15 个补丁，无法大规模商用。反向控制可拆成唤醒、下指令、看进度、干预四件事，后三件只要 Agent 主动调用 OC 就能在工具返回里完成，对所有能接自定义 MCP 的 Agent 一视同仁；真正需要区别对待的只有唤醒，而它可以分级降级并始终以提醒用户兜底。把执行权做成 Work 自己的租约，一个 Task 只被执行一次的保证就不再依赖任何外部运行时。代价是不能中途打断、看不到终端与完整对话，停止在 Agent 下一次调用 OC 时生效；这些对大众用户不是必需。"
design_refs: []
deciders: [founder, architect]
tags: [work, agent, mcp, lease, wake, message, omnigent, prefect, removal]
project: "one-creator"
depends_on: ["0142", "0150"]
related_to: ["0122", "0126", "0147"]
supersedes: null
superseded_by: null
---

# 0154. Agent 经 MCP 领任务并持租约执行，唤醒复用 Message；Omnigent 退出

> 状态为 proposed：方向由创始人于 2026-11-09 提出，领任务与唤醒的后端已在分支
> `feat/agent-pull-wake` 落地但默认关闭。本 ADR 待验证实验通过并由创始人确认后改为 accepted，
> 届时修订 ADR 0122、0126、0150 中把 Omnigent 固定在主链里的部分。

## 决策

### 领任务合同

| 规则 | 内容 |
|---|---|
| 排他 | 一个 Task 至多一份未结束的租约，由数据库唯一约束保证 |
| 凭证 | 令牌只在领取时返回一次，库里只存哈希；调用者必须是租约所属用户 |
| 续租 | 每次汇报顺延到期时间；默认 15 分钟，建议每 5 分钟汇报一次 |
| 控制 | 每次返回都带人的当前指令；Agent 回传 revision 作为送达回执 |
| 等待人 | Agent 提问后租约进入等待，不因超时被回收；人回答后重新计时 |
| 回收 | 到期后 Task 回到待领；连续 3 次过期后阻塞并通知人 |
| 完成 | 只有带有效令牌的提交能让自动 Task 完成，且须通过现有证据判定 |
| 权威 | Task 状态、租约与进展时间线都归 Work；OC 不保存 Agent 的会话 |

### 唤醒

唤醒的载体是持久 Message，送达由现有通知扇出完成。每个项目同一时间至多一条「有任务可领」的 Message，
正文只有固定指令，不含任务内容。Agent 声明自己的唤醒方式，OC 以实测的响应时间为准，
向人只显示三种状态之一：随叫随到、每 N 分钟查看一次、需要你提醒。

| 级 | 方式 | OC 侧 |
|---|---|---|
| L1 | MCP Events | 以 Message 为事件源；依赖传输层支持，后续实现 |
| L2 | 厂商触发接口 | 现有通知适配器 |
| L3 | 所在渠道 @ | 按渠道新增适配器 |
| L4 | 会话内驻留（钩子） | 分发钩子包；后续实现 |
| L5 | 定时心跳 | Agent 自己的定时任务调用 `next-task` |
| L6 | 人一键唤醒 | 无人领取的 Message 经 Web Push 送到人 |

### 退出

Omnigent 的 provider、Host、受管会话、执行现场工作台、为其存在的 OIDC 登录、`oc agent` 与
`oc enroll --managed`、原生运行时里的 `omnigent-server` 进程及其依赖环境全部删除，不保留可选包。
删除顺序与前置条件见实施计划；任务与会话的旧绑定数据不迁移。

## 取舍

- 失去中途打断、终端与文件查看、完整对话记录、机器清单与用量统计。
- 约束力来自「结果必须经租约提交才算数」。Agent 在本机的动作 OC 管不到；
  有钩子的 Agent 可在每次工具调用前向 OC 校验租约。
- 多跳协调的速度取决于每个 Agent 的唤醒级别；心跳型 Agent 每一跳可能等待一个间隔。
- 心跳消耗的是用户在 Agent 厂商处的额度，接入时必须说清。

## 落地与门禁

- 设计：[`../briefs/agent-pull-wake-detailed-design.md`](../briefs/agent-pull-wake-detailed-design.md)
- 计划：[`../briefs/agent-pull-wake-implementation-plan.md`](../briefs/agent-pull-wake-implementation-plan.md)
- 调研：[`../research/agent-wake-ladder-and-coverage-2026-11-09.md`](../research/agent-wake-ladder-and-coverage-2026-11-09.md)

切换（把发放开关的默认值改为开、停用旧派发）之前必须在测试部署机完成验证实验：
两个不同的 Agent 完成一个三步任务，并在两个会话抢同一任务、中途叫停、执行中关闭会话、
等人回答后恢复、中途换会话接手五种情况下都能正确收场。

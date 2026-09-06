---
id: "0133"
title: "Information Hermes、InfoInteractionOfficer 与消息工作面"
status: accepted
date: 2026-09-06
decision: "新增独立 Information Hermes 常驻实例，固定以 InfoInteractionOfficer Role 处理外部信息；ContentIngress 与 ContentOutgress 都作为该 Officer 经 OC App 调用的能力。Conversation Hermes 只拥有 Cockpit 对话。Cockpit 将原『今日』一级入口恢复为『消息』并增加『外部消息』子页；Information 的『能力与连接』归入一级『助理』，排在『自动化』之后。"
why: "Conversation 对话和外部信息具有不同的身份、凭据、会话、优先级和故障域。历史上把飞书与信息流挂到 Conversation，使外部单写者只停留在 Role 文档；ContentIngress 同时承担抽取和决策，也缺少对称的可靠出站面。独立 Information Hermes 能复用同一 Hermes 镜像和 OC App Contexture，同时把外部连续性、单写回复与可视化管道落在一个明确实例。"
design_refs: [system, modules, interfaces, runtime]
deciders: [founder, architect]
tags: [hermes, information, messaging, ingress, outgress, cockpit, single-writer]
depends_on: ["0044", "0120", "0125"]
superseded_by: null
---

# 0133. Information Hermes、InfoInteractionOfficer 与消息工作面

## 决策

### 1. 实例与 Role 分层

`Information Hermes` 是常驻 Provider 实例，拥有独立 Home、模型凭据、Session 和事件处理循环。
它不保存或解释 Goal、Project、Team、WorkItem 等业务事实。

`InfoInteractionOfficer` 是该实例固定操纵的 Team Profile。它是所有外部信息的判断者和外部回复单写者：

1. 甄别来源、可信度、价值和时效；
2. 调用 ContentIngress 把异构材料富化为可判断内容；
3. 决定直接回复、归档、形成摘要，或调用 OC App 的 Goal、Project、Work、Team 能力；
4. 调用 ContentOutgress 建立可靠送达意图；
5. 记录判断、业务动作和送达收据。

Profile 是 OC App Team 树中的声明真相。Information Hermes 收到传输信封后，为它建立原生 Session，
把该声明固定为 system prompt，并要求 Officer 首先经 Contexture 建立 Information Event。Information Hermes
Home 只保存 Provider Session、传输 spool 和配置；启动检查验证实例身份与 scope hook，不依赖手工执行
`hermes profile use`。

### 2. Information 能力边界

OC App 增加 Information application boundary，拥有统一信息事件及其处理轨迹：

```text
received → enriched → triaged → actioned → delivered → archived
```

- `ContentIngress` 只负责来源材料的规范化、正文抽取、OCR、ASR 和证据引用；不选择业务工作流。
- `ContentOutgress` 使用 `oc_app/platform/messaging` 已有的事务 Outbox、Inbox 幂等和 claim fencing；
  它负责可靠交付，不决定应该说什么。
- Information application 保存事件、阶段、Officer 决策、关联业务 ref 和 delivery receipt；ContentIngress 与
  ContentOutgress 是它内部的两个处理阶段，不再作为一级 OC App Module。
- InfoInteractionOfficer 是唯一把 Ingress 结果转成决策、并把决策转成 Outgress 请求的调用者。
- Information 的处理能力和下游连接由 `declaration_data/topology.yaml` 统一声明；新增开源 Connector 或
  内容工具只需增加实现及一条目录声明，Cockpit 不维护另一份产品清单。

IM Channel、RSSHub、LangBot fallback、SaaS webhook 等连接器只转换为统一 transport envelope，且不持有判断或回复权。
连接器把 envelope 交给 Information Hermes，只有持有 InfoInteractionOfficer Profile 的 Agent 才能通过
OC App Contexture 创建统一 Information Event。连接器不能调用 OC App domain HTTP API。
普通信息流先执行确定性去重、聚合和优先级筛选；只有需要理解或行动的事件才启动模型回合。

### 3. Hermes 实例拓扑

| 实例 | 职责 |
|---|---|
| Conversation Hermes | Cockpit 对话和 Hermes WebUI |
| Information Hermes | IM、Webhook、媒体信息流、外部判断和唯一回复 |
| Cron Hermes | Schedule 与无人值守触发 |
| Team Hermes | API-only Team 能力建设协作 |

“Resident Hermes”继续是一类 Provider 使用方式。物理实例按职责和故障域隔离，每项职责只有一个 owner。
所有实例共享 `hermes/build/agent` 的 pinned image，不复制 Hermes 底座。

### 4. Cockpit 消息工作面

Cockpit 根入口继续使用兼容 URL `/`，一级导航名称从“今日”改为“消息”。消息是虚拟秘书筛选后递交给
用户的关注面，与代表秘书本身的“助理”处于同一级。消息内部子页为：

- 待我处理：跨业务域需要人判断的内部事项；
- 外部消息：Information Hermes 的事件队列、Officer 判断、动作与送达轨迹；
- 状态更新：无需行动的内部事实变化；
- 今日方向：当前主线、周落点与停止边界。

“助理”的二级页依次为“对话 / 自动化 / 能力与连接”。其中“能力与连接”展示 Information 的处理能力，
以及入站 Connector、Agent 工具面、内容工具和出站 Connector；它描述秘书可使用的信息能力，不属于消息队列视角。

外部消息不是 Conversation 的聊天副本。页面按事件展示固定节点、证据和控制动作；需要人补充说明时，
输入附着到选中的 Information Event，不创建 Conversation Session。

### 5. 单写与出站权限

- 线程回复与主动外发都由 ContentOutgress 创建可靠消息，Information delivery worker 调用平台 adapter 交付。
- 其他 Agent 通过 OC App 提交发送意图，不直接拥有平台发送权限。
- agentgateway 保持共享；Information 路由获得受控发送工具，其他路由按工具级授权只读或禁用发送。
- Conversation Hermes 声明和 Compose 不再持有 Lark/Feishu 凭据或 `external-interaction` responsibility。

### 6. 迁移顺序

1. 落 Information Module 的事件、内部 Ingress/Outgress 阶段和只读 Cockpit 投影；
2. 建 `hermes/instances/information/`，以独立 Home 启动并验证 Contexture Role；
3. 接一条测试 transport envelope，完成 Connector → Officer → OC App → Outgress 的闭环；
4. 停止 Conversation 的飞书 Channel，把唯一 App 长连接和凭据移动到无决策权的 Information connector；
5. 验证一条真实消息只产生一次回复，再从 Conversation 删除外部职责；
6. RSSHub 改为投递 Information Event，停止共享文件 inbox；
7. 没有非原生平台消费者时停止 LangBot，源码只作为可选连接器保留；
8. 迁移散落的直接 `lark_notify` 调用，最后清理旧 router、watcher 和失效说明。

## 验收

- Conversation 与 Information 使用不同 Home、Session、凭据和部署目标；
- Information 启动时能证明固定 Role 为 InfoInteractionOfficer；
- 一条外部事件具有完整、可恢复、幂等的处理轨迹；
- 一条飞书消息只回复一次，并回到原线程；
- 批量新闻经过合并，不按条启动模型；
- 其他 Agent 不能绕过 Information Outgress 对外发送；
- Cockpit“外部消息”页不依赖 Conversation API；
- Cockpit“助理 → 能力与连接”页只读取 Information API，旧消息能力链接迁移到该助理子页；
- Information Hermes 可单独构建、重启和回滚。

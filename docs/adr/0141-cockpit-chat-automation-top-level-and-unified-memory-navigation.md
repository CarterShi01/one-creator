---
id: "0141"
title: "Cockpit 将聊天与自动化提升为一级入口，并统一记忆导航"
status: accepted
date: 2026-09-21
decision: "删除一级『助理』容器，把『聊天』和『自动化』提升为与『消息』并列的一级入口；Information 能力目录迁入『系统 → 信息集成』，原系统『连接』改名『接入与权限』；删除『空间 → 记忆』，把 Desk 文件、长期 Memory 与 Task Context 统一收进『知识 → 记忆』，以『资料库 / 长期记忆 / 任务记录』三个三级工作视角呈现。"
why: "聊天与自动化已经是高频、可独立到达的完整工作面，继续藏在『助理』下只增加一层导航；系统原『连接』管理 OC 安全准入，而 Information 目录管理外部信息流，二者应并列命名而不是混成一个列表；Desk、长期 Memory 与 Task Context 已共用 OpenViking 正文底座，适合共享入口和检索心智，但它们的 owner、授权、可信度与写入规则仍必须保持分离。"
design_refs: [30-interfaces/cockpit, 20-modules/knowledge, 20-modules/information]
deciders: [founder]
tags: [cockpit, navigation, chat, automation, system, knowledge, memory, openviking]
depends_on: ["0133", "0136", "0137", "0138"]
related_to: ["0113"]
---

# 0141. Cockpit 将聊天与自动化提升为一级入口，并统一记忆导航

## 决策

一级导航固定为：

```text
消息 / 聊天 / 自动化 / 工作台 / 空间 / 知识 / 系统
```

- “聊天”继续使用 Conversation Hermes 和原生 Session；只是导航层级与用户命名改变。
- “自动化”继续使用 Cron/Schedule authority；不与工作台的自动执行现场合并。
- 系统的“接入与权限”管理机器、Agent、程序凭据、成员和权限。
- 系统的“信息集成”管理 Information 的输入渠道、处理能力、Agent 工具面和输出渠道。

知识入口固定为：

```text
知识
├── 记忆
│   ├── 资料库
│   ├── 长期记忆
│   └── 任务记录
└── 笔记
```

“资料库”是原 Desk 的可管理文件树；“长期记忆”是全局与 Project 的筛选后材料；“任务记录”是按
Project → Root Task → Task → Document 下钻的工作与归档证据。三者共用 OpenViking 不等于合并业务
authority：稳定 ref、ACL、CAS/回收、scope/trust 和晋级规则保持各 owner 原合同。

## 兼容

旧 `v=assistant`、`v=assistant&assistant=automation`、`v=assistant&assistant=capabilities`、
`v=map&kind=memory` 与 `v=memory&knowledge=files` 深链由 canonical route 层 replace 到新位置。
Provider API、正文数据和稳定业务 ref 不迁移。

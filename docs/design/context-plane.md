---
doc: design
title: "Context Plane — 宿主协议、按需 Resources 与 SessionEnvelope"
status: current
summary: "Context Plane 由宿主 ContextProtocol、按需 owner Resources 和 application SessionEnvelope 组成；WorkItem 生命周期负责单期沉淀，Memory 等 owner 负责长期沉淀，A2A 负责协作传递。"
canon: context
adrs: ["0115", "0113", "0112", "0110", "0100", "0096", "0095", "0086", "0085", "0081", "0080", "0069", "0062", "0061", "0057", "0049"]
last_reconciled: "2026-08-15"
---

# Context Plane

本章回答 Context 与 A2A、MCP、Execution、Storage 的分工。接口细节以
[`context-interface.md`](context-interface.md) 为准。

## 0. 一句话

> Context Plane 让业务对象把“围绕我工作所需的地图与纪律”编译成小而可重建的 ContextPack。

它不拥有正文、不保存独立生命周期，也不充当所有 Resource 的聚合网关。

## 1. 分工

| 层 | 拥有 |
|---|---|
| A2A / Card mailbox | Agent、Card、Hand 之间的任务传递与交接 |
| MCP Resources | 稳定 URI 的按需读取 |
| Context Protocol | 宿主的 Source/Sink/Channel 地图和执行纪律 |
| Execution | Card/DAG、lease、run、Session 创建 |
| Storage | 物理 custody、备份与恢复 |
| Memory/Desk/Notebook/Project/WorkItem | 各自正文和 mutation authority |

Context identity 恒等于宿主 ref，例如 `project://one-creator/context` 是 Project 的派生 Resource；不存在
独立 context id。WorkItem、Work Unit 与 Board 共享可解析绑定，但仍是不同 owner 的对象。

## 2. 一次工作的链路

```text
认证 principal + receiver + budget
                 │
                 ▼
Goal / Project / WorkItem ContextProtocol
                 │ compile
                 ▼
ContextPack：guide + instructions + URI inventory
                 │
        ┌────────┴────────┐
        ▼                 ▼
SessionEnvelope       resources/read
主动投递小索引         按需读取正文
```

Pack 不复制 Project 文档、Memory、Desk、Notebook 或 Work Unit 正文。Agent 只在任务需要时跟随 URI；权限
仍由 owner Resource 在读取时裁决。

## 3. 生命周期与沉淀

WorkItem 从创建、规划、执行到 accept/abandon 是单期生命周期。过程溢出写入 Work Unit 的 context、
reports、outputs 和 Artifact Index；Card body 保持自足但不膨胀成知识库。

关单不是 Context gate，而是一次整体验收与沉淀判断：

- 只对本单有用的正文留在归档 Work Unit；
- 跨任务仍成立的事实，经 Memory owner operation 写入长期层；
- 外部资料进入 Notebook 仍需显式 capture；
- 临时文件进入 Desk 仍需显式 ref；
- Session transcript 默认属于 Provider/Execution，不自动晋升。

## 4. 读取原则

- 稳定地址使用 owner Resource；搜索、诊断和 mutation 使用 Tool；
- 本进程也走相同 owner service，不绕过授权直接拼物理路径；
- required Source 先保留，再按 budget 截断 optional Source；
- unavailable external authority 明确报错，不伪装成“没有 Source”；
- denied 与 absent 对未授权调用方同形；
- recovery snapshot/export 只供恢复 purpose，不参加正常读取。

## 5. 协议映射

| 语义 | 当前机制 |
|---|---|
| 业务主体 | Goal / Project / WorkItem Model |
| 执行步骤 | Backlog Card/DAG |
| 本次尝试 | lease / run event / runner execution |
| 正式交付物 | Work Unit Artifact Index |
| 按需正文 | owner MCP Resource |
| 主动会话边界 | SessionEnvelope |
| 长期知识 | Memory Authority |
| 外部知识库 | Notebook Authority |

## 6. 不变量

- Context 不成为独立 Citizen 或正文 authority；
- MCP Resource 注册不等于内容自动注入；
- Session boundary 与 MCP adapter 共用唯一 compiler；
- A2A 传协作，不替代可寻址长期知识；
- Context configuration 只能收窄，不能扩大 authorization/tool policy；
- 全局发现来自 Capability Catalog 与 MCP 原生 list/templates，不来自 Context 聚合入口。

---

*维护：本章只维护当前分工；决策史留在 ADR。*

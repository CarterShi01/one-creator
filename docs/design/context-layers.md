---
doc: design
title: "Context Layers — Subject、Source、Environment 与 Disclosure"
status: current
summary: "Context 不再维护全局 carrier 表；每个宿主 ContextProtocol 声明 typed Source/Sink/Channel，ContextEnvironment 提供认证现场，Disclosure 决定能力和内容如何进入接收方。"
canon: context-layers
adrs: ["0115", "0113", "0101", "0021", "0057", "0061", "0062", "0069", "0080", "0081", "0085", "0086", "0091", "0095", "0096", "0098", "0099", "0100"]
last_reconciled: "2026-08-15"
---

# Context Layers

## 0. 四个正交概念

| 概念 | 回答 | 真相源 |
|---|---|---|
| Subject | 这次围绕谁工作 | Goal / Project / WorkItem Model |
| Source | 有什么稳定地址可按需读取 | owner ContextProtocol inventory |
| Environment | 谁在何种 receiver/visibility/budget 下工作 | 认证运行现场 |
| Disclosure | 哪些能力与内容在何阶段可见 | Domain Capability Catalog + session compiler |

旧全局 carrier registry、tier、root tree 与聚合 catalog 已删除。它们是迁移期模型，不再是当前运行或
验证输入。

## 1. Source 不是正文副本

一条 Source 至少包含 id、kind、ref、purpose、when-to-read；还可声明 required、access、audience 和
budget。ref 必须是 owner 可解析的稳定 URI。ContextPack 只携 Source metadata，不携正文。

典型地址：

```text
project://...       结构化 Project
repo://...          Project 文档
workitem://...      结构化 WorkItem
work://...          Work Unit 文件
artifact://...      已接受 Artifact metadata
memory://...        长期 Memory
desk://...          principal Desk 文件
notebook://...      外部 Vault 文档
board://...         Card projection
```

## 2. 从 Source 到 LLM

```text
ContextProtocol inventory
        │
        ├─ required：优先保留
        ├─ optional：稳定顺序按 budget 选择
        └─ omitted/truncated：显式披露
                 │
                 ▼
ContextPack 小索引 ── resources/read ── owner 正文
```

“已列出”不等于“已授权”，读取时仍做 owner/visibility 判断；“当前不可用”也不等于“不存在”，必须返回
明确 unavailable 错误。

## 3. Disclosure 归属

能力披露由 `.gen/domain-surfaces.v2.json`、Brain SurfaceRegistry/McpClientManifest 和 Agent Profile
共同提供域摘要、Resource templates、mutation metadata 与身份说明；目标命令 bundle 由 Distribution
提供。内容披露由 ContextPack、SessionEnvelope 与 owner Resource 共同完成。

不再从全局 carrier 表派生 tier、promote graph 或 read schemes。长期沉淀由目标 owner mutation 表达，
例如 Memory append、Notebook capture、WorkItem accept；Context 只把 Sink 列进地图。

## 4. 持久度

| 层 | 例 | 生命周期 |
|---|---|---|
| Session / Provider | transcript、provider private state | Hand/session |
| Work Unit | context、report、output、Artifact Index | WorkItem，关单后归档 |
| Project Git | design、ADR、research、product、runbook、reference | Project |
| Memory / Notebook / Desk | 长期事实、外部知识、普通文件 | 各 Authority 自己定义 |

介质与持久度由 Storage/owner 决定，不由 Context scheme 推断。

## 5. 不变量

- Source 必须有地址和 owner；
- Pack 不复制正文，不把物理路径当业务 ref；
- Environment 不持久化；ContextConfig 不携运行句柄；
- required Source 不被 budget 丢弃；omission 必须可见；
- unavailable Source 不被静默删除；
- Sink 只能指向已声明 mutation，不能绕过目标 owner；
- 全局能力名录只有 Domain Capability Catalog 一份；
- recovery/cached/derived 数据不得冒充正常 Source authority。

---

*维护：新增 Source kind 或 disclosure 机制时更新 owner protocol 与本章，不恢复全局 carrier truth。*

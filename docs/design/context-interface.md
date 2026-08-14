---
doc: design
title: "Context Protocol — 宿主成员、运行环境与可重建 ContextPack"
status: current
summary: "Context 是 Goal、Project、WorkItem 的 required member；实例只持久化 ContextConfig，运行句柄只进入 ContextEnvironment，ContextPack 由各 owner Context Protocol 经唯一 application compiler 确定性生成。顶层 Context 公民、聚合读面与 carrier catalog 已退役。"
canon: context-interface
adrs: ["0115"]
last_reconciled: "2026-08-15"
---

# Context Protocol

本章接替旧 Context Canon，描述 P15 收口后的当前接口。决策过程保留在 ADR 和 handoff；这里不保留
迁移期兼容形状。

## 0. 一句话

> Context 不是独立业务对象，而是 Goal、Project、WorkItem 围绕自身工作时必备的协议成员。

每个宿主仍拥有自己的 identity、owner、visibility、revision 与 lifecycle。Context 只回答：本次工作应
看到哪些可寻址 Source、可调用哪些 Sink、通过哪些 Channel 协作，以及接收方必须遵守什么纪律。

## 1. 唯一对象形状

```text
Goal / Project / WorkItem
├── model.py       业务事实与 required context 字段
├── manager.py     owner operation 与 Resource 反射
└── context.py     ContextProtocol 的 guide / inventory / instructions / compile
```

不存在 `ContextManager`、Context CRUD、独立 context id 或第二正文库。顶层 `context/` domain、
`context_read`、`context://index` 和 carrier catalog 已删除；全局发现由 Capability Catalog 与 MCP
`resources/list`、`resources/templates/list` 完成。

## 2. 三个契约对象

### 2.1 ContextConfig

`domain/context.py::ContextConfig` 是随宿主持久化的严格 JSON 结构：

```json
{
  "version": 1,
  "environment": {
    "session_policy": "current",
    "memory_scopes": ["project"],
    "desk_policy": "explicit-refs",
    "notebook_policy": "explicit-refs",
    "inheritance": ["project", "goals"],
    "explicit_refs": []
  },
  "sources": [],
  "sinks": [],
  "channels": []
}
```

它只保存实例差异和收窄规则。绝对路径、正文、token、session id、连接、client 与 provider handle
不得进入数据库。Work Unit 绑定是 `sources[].ref = work://...`，没有旧 root field 或 fallback。

### 2.2 ContextEnvironment

`ContextEnvironment` 由认证请求现场解析，持有 principal、receiver、visibility、budget 和可选运行句柄。
它不持久化，也不接受调用方用配置伪造 owner 或权限。

### 2.3 ContextPack

`ContextPack` 是 receiver-specific 的派生 JSON：

```text
schema_version · subject_ref · receiver
guide · inventory{sources,sinks,channels} · instructions
omitted · truncated
```

相同代码版本、subject 与 environment 必须生成字节规范化后相同的 SHA-256。Pack 只列地址和纪律，
不聚合 Source 正文；budget 截断必须通过 `omitted/truncated` 显式披露。

## 3. ContextProtocol

协议闭集定义于 `domain/context.py`：

```python
class ContextProtocol(Protocol):
    target: type
    resource_template: str
    def guide(self): ...
    def inventory(self, subject, environment): ...
    def instructions(self, subject, environment): ...
    def compile(self, subject, environment): ...
```

规则：

- `guide()` 只描述类型级拓扑，不复述实例字段；
- `inventory()` 返回 typed Source/Sink/Channel，Source 必须使用稳定 URI；
- `instructions()` 表达执行纪律，不能扩大 authorization；
- `compile()` 必须委托 `compile_context()`，不另写预算或排序算法；
- `Manager(..., context=<Protocol>)` 只登记宿主协议，不恢复 Context 一级公民。

当前宿主实现锚点是 `goal/context.py`、`project/context.py`、`workitem/context.py`。

## 4. Source、Sink 与 Channel

| 类型 | 回答 | 边界 |
|---|---|---|
| Source | 可读什么、地址、用途、何时读 | 正文由 URI owner Resource 提供 |
| Sink | 可写到哪里、operation、approval | 写入仍由目标域 mutation 鉴权 |
| Channel | 如何跨 Card/Hand 协作 | 不创建第二消息或状态 authority |

Unavailable external authority 必须由对应 Resource read 返回明确错误。编译器不得因为当前读不到就从
inventory 静默删除 Source；“未选择”与“Source 不可用”是不同事实。

## 5. Authority 与持久化

Goal、Project、WorkItem 及其 ContextConfig 位于中央 `$OC_STORAGE_ROOT/state/oc.db`。Project documents
在 Project Git Resource，Work Unit/Backlog/Artifact Index 在 Storage durable Git，Memory、Desk、Notebook
由各自 Authority 提供，Provider Home 属 Hermes provider。

旧 `state/tenants/<principal>/oc.db` 已降为 `recovery.legacy-runtime-db`，Catalog
`normal_read=false`；它既不是 dual reader，也不能在 production path 被解析。

## 6. Owner Resources

| URI | Owner |
|---|---|
| `goal://*`、`area://*` | Goal |
| `project://*`、`project-intent://*`、`repo://*` | Project / Project Intent |
| `workitem://*`、`work://*`、`artifact://*` | WorkItem / Work Unit |
| `memory://*` | Memory |
| `desk://*` | Desk |
| `notebook://*` | Notebook |
| `board://*` | Execution |

Resource registration由 owner provider 直接完成。稳定地址用 Resource；搜索、过滤、诊断和 mutation
才使用 Tool。Artifact 只返回 metadata 与显式 refs，正文继续由 ref owner 提供。

## 7. Session boundary

唯一语义 compiler 位于 `brain-mcp/app/context_compiler.py`：

```text
ContextProtocol.compile(subject, environment)
          ├─ MCP /context Resource
          └─ SessionEnvelope boundary
```

`SessionEnvelope = subject projection + ContextPack + runtime_policy`。Runner 从 Card 解析 WorkItem，Command
从显式 target 解析 Goal/Project/WorkItem，Gateway/Cockpit Action 从授权 target ref 编译。普通聊天没有宿主
时不伪造 Context citizen。

## 8. WorkItem 生命周期

WorkItem Context 的 required Sources 是 WorkItem row 与唯一 Work Unit ref。Project、Goal、Card projection
按需列出；跨 Card 正文写 report，正式交付物进入 Artifact Index，关单时只有仍跨 WorkItem 成立的结论
才经 Memory 等 owner operation 沉淀。

P13 已完成一次不可逆 fresh cut：旧 WorkItem/runtime/Work Unit/export 由绑定 manifest、backup、restore、
dry-run 和人工 receipt 清理；中央 Object DB 全程是 protected inventory。当前没有旧字段、dual reader 或
compatibility fallback。

## 9. 验证不变量

- ContextConfig schema 严格且 required，不含物理路径或运行句柄；
- 相同 subject/environment 的 ContextPack canonical hash 相同；
- required Source 不受 budget 截断；所有 omission 都可见；
- explicit refs 由 owner Resource 解析，越权与不存在对外同形；
- unavailable authority 明确失败，Source 不被静默删除；
- recovery store 不能以 runtime purpose 解析；
- 运行代码、配置、生成物与 CI 中没有旧 Context 兼容符号；
- Memory 与 Desk capability 不因 Context 退役减少。

代码与验收锚点：`domain/ops/selftest_context_protocol.py`、
`brain-mcp/tests/selftest_goal_project_object_context.py`、
`brain-mcp/tests/selftest_owner_body_resources.py`、`tools/context_recovery_acceptance.py`。

---

*维护：Context 接口改变时就地更新本章并刷新 `last_reconciled`；迁移过程写 ADR/handoff，不恢复第二 Canon。*

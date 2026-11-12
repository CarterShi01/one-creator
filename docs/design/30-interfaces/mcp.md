---
doc: design
title: "Contexture MCP 接口"
status: current
summary: "Runtime `/mcp` 提供渐进发现与业务执行；独立 Architecture `/architecture/mcp` 只提供渐进查询和 Brain Prompt。"
canon_ref: interfaces
last_reconciled: "2026-11-07"
owns: [mcp]
---

# Contexture MCP 接口

术语索引：[Role](../glossary.md#role)、[Telemetry](../glossary.md#telemetry)、[Capability](../glossary.md#capability)、[DisclosureAPI](../glossary.md#disclosureapi)、[ExecutionAPI](../glossary.md#executionapi)、[authority](../glossary.md#authority)、[owner Module](../glossary.md#owner-module)、[Module API](../glossary.md#module-api)、[Application](../glossary.md#application)、[Host](../glossary.md#host)、[principal](../glossary.md#principal)、[Hand](../glossary.md#hand)。

[Contexture](../glossary.md#contexture) 是新 `oc_app` 的应用框架基础。它把声明的 Role、Skill、Tool、
Resource 和 Prompt 编译成运行索引，再由 MCP Host 暴露为一个 streamable-http endpoint。上游框架项目
见 [`CarterShi01/Contexture`](https://github.com/CarterShi01/Contexture)。

## 1. 两个独立 MCP

Runtime 监听 `:8932 /mcp`，由 bound Runtime Index 组合 `DisclosureAPI` 与 `ExecutionAPI`；Architecture
监听 `:8933 /architecture/mcp`，由独立数据编译 unbound Architecture Index，只组合 `DisclosureAPI`。
二者不是一个 endpoint 的 mode，也不共享 Index、Binding、Resource、credential 或 MCP session。

## 2. Runtime 网关合同

Hand 常驻的工具面是五个网关操作：

| 操作 | 作用 | 写风险 |
|---|---|---|
| `contexture_discover` | 从根或当前位置取得摘要导航 | 只读 |
| `contexture_inspect` | 批量查看候选节点及其直接成员的纯 routing cards，不激活 instructions | 只读 |
| `contexture_open` | 打开 Role/Skill/Tool，取得下一层说明或 schema | 只读 |
| `contexture_invoke_read_only` | 只允许调用标注为只读的 Tool | 只读 |
| `contexture_invoke` | 调用可写 Tool，宿主可在执行前要求人类确认 | 可能写 |

Resource 通过稳定 URI 读取，Prompt 由 Contexture MCP server 提供。能力正文 live 来自 OC App，不复制
到每个 Hand 的安装目录。

Runtime 不提供集中的用户命令。流程属于拥有资源的模块（[ADR 0158](../../adr/0158-actions-belong-to-the-module-that-owns-the-resource.md)）：
五个一级资源 `agent`、`project`、`team`、`work`、`message` 各自在 `oc_app/capabilities/<module>/actions.py`
声明动作，正文在同目录的 `actions/<name>.md`。动作是该模块 Role 下的 Skill，`uses` 只绑定本模块的节点；
客户端经 `GET /v1/actions` 取得按钮和要复制的那一句话，正文只在 Agent 打开动作时经 MCP 下发。
原 `oc` 命令根（十条斜杠命令与同名 Prompt）和 Project 目录绑定已于 2026-11-12 删除。Project Type 的行为仍由
`team/<type>` Role 承载。已有 Instance 升级时由 `graph_admin` 的 `core_nodes_retired` 检查触发一次核心迁移，
把退役节点从托管图中移除。

Architecture 固定只有 `contexture_discover`、`contexture_inspect`、`contexture_open` 三个 MCP 查询工具，以及 `brain`/`goto`
Prompt。它没有 invoke 和 Resource；其中结构性的 Tool card 只表达 Provider/authority 事实，不带 schema 或
Binding，无法执行。其 discover 根是 `one-creator-system` 与 `one-creator-business`：前者解释架构责任和
authority seam，后者给 Agent 一份真实 Runtime 业务域的只读导航，但不把 Runtime Role 或 Binding 混入
Architecture Index。

## 3. 展示语言与稳定身份

Runtime 与 Architecture MCP 的默认展示语言是 `zh-CN`。Runtime 可通过
`OC_MCP_LOCALE` 选择语言；Architecture 优先读取
`OC_ARCHITECTURE_MCP_LOCALE`，未配置时继承 `OC_MCP_LOCALE`。当前 OC
语言包提供 `zh-CN` 与 `en`，因此 `en-US` 等区域变体会回退到 `en`，未知
语言则回退到 `zh-CN`。语言在 Server 构建时确定，一个 MCP session 内不会
切换。

语言包只控制 Server 标题、固定网关标题，以及由稳定 ref 定位的业务 Module
路由标题和描述。`contexture_*`、Module `name`、稳定 `ref`、Tool Schema、
读写分类与 instructions 都不随语言变化；所以切换语言不会破坏 Agent 调用、
权限、遥测或已保存的 ref。普通 MCP 初始化没有可移植的 locale 协商字段，
具体 Host 若提供 locale，可在创建 Server 前映射到同一个 Contexture 接口。

## 4. 编译与调用

`oc_app.bootstrap.application.app` 登记所有根 Role 和 `OcApplicationRuntime`；`compile_application` 在 Host
构建时解析一次。调用时 Contexture 从 path 找到 Capability 实例、校验输入、注入 Runtime，并在 principal
上下文中执行。内部 Tool 从 `runtime.services` 调同名 Module API。外部 MCP Tool 的链路固定为：

```text
Hand → OC Runtime /mcp → Team Role → generated/curated Tool
→ AgentGatewayChannel → authenticated /bindings/<id>
→ agentgateway single target route → leaf MCP
```

Hand 的 Distribution manifest 只安装 OC Runtime 或 Architecture server，不包含叶子 MCP endpoint/token。
一个 binding 一条 single-target route，保持上游原生工具名；网关精确 allow-list 与 OC 运行时合同校验共同
阻止未审阅工具被自动暴露。

Runtime 根 `message` 以 `list-messages/get-message/mark-message-read/snooze-message/acknowledge-message`
暴露 principal Inbox。Tool 只调用 `MessageApplication`，不访问 Repository、Assistant 或 Session Provider。连接 MCP
不会预读 Inbox；更不会唤醒、创建或向闲置 Session 推送 Message。

## 5. 认证与披露

streamable-http MCP 使用 Bearer 认证。外部桌面 Agent 可以通过 RFC 9728/RFC 8414 发现同一 OC
实例的 OAuth authority，以 Authorization Code + PKCE `S256` 取得 resource-bound 的短期
`oauth_mcp` credential；已有本机 Hand 仍可使用 Account 签发的兼容 credential。Contexture 控制“当前
披露哪些描述”，owner Module 控制“当前身份能否读取或修改对象”。read-only 网关不能调用写 Tool；
bootstrap credential 不能进入 `/mcp`。

Runtime credential 必须是 `credential_kind=hand|oauth_mcp` 且含 `oc:mcp`；OAuth credential 只能进入
MCP，不能进入 Account 或人类 REST surface。Architecture credential 必须同时是
`credential_kind=architecture` 和 `oc:architecture`。任一有效凭据进入另一 endpoint 都返回 403，缺失或无效
凭据返回 401。Architecture 同样渐进加载，冷启动只显示两个架构根；进入系统责任后才会在更深层看到具体
Provider，进入业务根则看到业务域摘要和代表性 Runtime ref。健康、连接、队列和实例留在 owner Module、
provider 或专业诊断接口。

## 6. 验证与索引

`uv run contexture check` 验证应用可编译；`contexture list/inspect` 检查树形接口；能力 manifest 编译器
验证 Distribution 的公开面。[MCP Role 全局图谱](mcp-role-map.md)列出两个 MCP 从 gateway、root Role 到
所有子 Role、Skill、Tool 的完整结构；它和 Cockpit 动态图谱来自同一份带 digest 的生成物。完整 Contexture
心智模型、四网关设计与 Host API 见上游 README。

代码锚点：`oc_app/bootstrap/application.py:46`、`oc_app/hosts/service/mcp.py:1`、
`oc_app/hosts/service/application.py:57`、`tools/distribution/compile_capability_manifest.py:1`、
`tools/verification/deployment_contract/mcp_call.py:1`。

---
doc: design
title: "Contexture 能力模型"
status: current
summary: "Capability 用 Contexture Role、Skill、Tool 与 Resource 描述可发现的 Agent 接口，并通过同名 Module API 执行业务；声明树不是第二套业务模型。"
canon_ref: application
last_reconciled: "2026-08-31"
owns: [capability-model]
---

# Contexture 能力模型

术语索引：[Role](../glossary.md#role)、[owner Module](../glossary.md#owner-module)、[Module API](../glossary.md#module-api)、[Application](../glossary.md#application)、[Host](../glossary.md#host)、[principal](../glossary.md#principal)、[Hand](../glossary.md#hand)。

[Contexture](../glossary.md#contexture) 把 Agent 接口建模为一棵逐层打开的对象树：Role 定义职责和
导航，Skill 提供程序，Tool 提供带 schema 的确定性调用，Resource 提供稳定 URI 的可读内容。
[Capability](../glossary.md#capability) 是这组声明在 OC App 中的统称。

## 1. 声明与执行分离

Capability 文件只做四件事：命名可发现对象、描述用途、声明输入输出 schema、把调用翻译到注入的
Module API。业务实体、权限政策、状态机和持久化都留在 owner Module。Team 的 Profile/Skill/Tool
声明同样使用 Contexture 原生对象，不另建 Profile 数据库。

MCP 是 Capability 的发现、读取和调用边界，不是内部类型擦除。外部 function、command、plugin、
methodology 或 resource 可以包装成独立 MCP provider，再由本应用的 Tool/Resource 做窄适配，由 Skill
描述模型应遵循的程序，由 Role 组织职责和最小能力面。这样“能力皆可 MCP 化”带来统一接入和组合，却
不会把非确定性程序伪装成 Tool，也不会让上游服务的全量操作自动变成内部权限。

Team Ops 是这条适配原则的首个系统内部实例：`team/ops` 在 Contexture 中定义稳定业务语义，固定 revision
的 SkillOpt-Sleep 通过内部 MCP 实现 Skill 评测、暂存与原生 cron。包装器按 operation 做 allowlist，
所以“上游具备 adopt”不等于“内部 Tool 可以 adopt”。Agent、Cockpit 和 Provider cron 都落到同一 Module
API；MCP 只统一调用，不取得 Team 声明 [authority](../glossary.md#authority)。

`ApplicationServices` 作为 Channels 注入所有 Role。Contexture 构造能力对象一次，但 Tool 执行时
才读取当前 principal 和服务。Resource 的 `opens` 指向树中真实查询节点，URI 是客户端稳定地址，
不是文件路径。

## 2. 渐进披露

客户端常驻的 MCP 工具只有 discover、open、invoke 和 invoke-read-only 四类网关操作。根导航先给
角色摘要；打开 Role 才看见子 Role、Skill 和 Tool 卡；打开 Skill 才取得完整程序；invoke 才执行。
因此能力数量增长不会把全部说明塞进模型初始上下文。

## 3. 公开面编译

`tools/distribution/compile_capability_manifest.py` 从 Contexture 应用编译目标无关 manifest。
Distribution 消费 manifest 生成安装计划，但不会把 Role/Skill/Tool 正文复制到 Hand。本地声明变化在
下一次 MCP open 即生效，安装包只需要维持 endpoint 与宿主原生壳。

## 4. 代码索引

- `oc_app/bootstrap/application.py:5`：Contexture facade 与根应用。
- `oc_app/capabilities/work/role.py:1`：业务 Role 示例。
- `oc_app/capabilities/commands/role.py:1`：交互程序入口。
- `oc_app/capabilities/team/tools/__init__.py:1`：外部 MCP 操作的最小披露与 gateway 路由。
- `oc_app/modules/team/adapters/catalog.py:1`：声明到普通 DTO 的投影。
- `tools/distribution/compile_capability_manifest.py:1`：公开能力编译。

Contexture 的完整框架概念、MCP 网关合同和 Host API 见
[`Contexture README`](https://github.com/CarterShi01/Contexture/blob/master/README.md)。

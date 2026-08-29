---
doc: design
title: "Contexture MCP 接口"
status: current
summary: "OC App 将 Contexture 能力树投影成单一 `/mcp` endpoint，客户端通过四个网关工具逐层发现、打开和调用 live Capability。"
canon_ref: interfaces
last_reconciled: "2026-08-26"
owns: [mcp]
---

# Contexture MCP 接口

术语索引：[Role](../glossary.md#role)、[Telemetry](../glossary.md#telemetry)、[Capability](../glossary.md#capability)、[owner Module](../glossary.md#owner-module)、[Module API](../glossary.md#module-api)、[Application](../glossary.md#application)、[Host](../glossary.md#host)、[principal](../glossary.md#principal)、[Hand](../glossary.md#hand)。

[Contexture](../glossary.md#contexture) 是新 `oc_app` 的应用框架基础。它把声明的 Role、Skill、Tool、
Resource 和 Prompt 编译成运行索引，再由 MCP Host 暴露为一个 streamable-http endpoint。上游框架项目
见 [`CarterShi01/Contexture`](https://github.com/CarterShi01/Contexture)。

## 1. 网关合同

Hand 常驻的工具面是四个网关操作：

| 操作 | 作用 | 写风险 |
|---|---|---|
| `contexture_discover` | 从根或当前位置取得摘要导航 | 只读 |
| `contexture_open` | 打开 Role/Skill/Tool，取得下一层说明或 schema | 只读 |
| `contexture_invoke_read_only` | 只允许调用标注为只读的 Tool | 只读 |
| `contexture_invoke` | 调用可写 Tool，宿主可在执行前要求人类确认 | 可能写 |

Resource 通过稳定 URI 读取，Prompt 由 Contexture MCP server 提供。能力正文 live 来自 OC App，不复制
到每个 Hand 的安装目录。

`/do`、`/next`、`/project`、`/ocgoal`、`/adopt`、`/oc`、`/runner` 等用户命令是 Contexture Prompt 打开的
同源 Skill，不是 shell command 文档。Prompt 可以在 Agent 内调用 OC Client 的本机协议；其中 `/adopt`
负责“当前目录历史证据 → frozen object diff → 用户 review → 可恢复 apply/checkpoint”，`/project bind|sync`
与它共用 Project Binding。没有 MCP Prompt 原生面的 Hand 只能从同一声明生成薄壳，不能维护第二份程序正文。

## 2. 编译与调用

`oc_app.bootstrap.application.app` 登记所有根 Role 和共享 Channels；`compile_application` 在 Host
构建时解析一次。调用时 Contexture 从 path 找到 Capability 实例、校验输入、注入
`ApplicationServices`，并在 principal 上下文中执行。Tool 再调用同名 Module API。

## 3. 认证与披露

streamable-http MCP 使用 Bearer 认证。Contexture 控制“当前披露哪些描述”，owner Module 控制“当前
身份能否读取或修改对象”。read-only 网关不能调用写 Tool；bootstrap credential 不能进入 `/mcp`。

业务责任和系统责任使用同一个 MCP、同一个编译 Index 与同一套 Disclosure。普通 `open` 继续按分支渐进
给出 instruction、下一层成员和显式 uses；parent/members/dependents 等全图关系由 `architecture` Role 的
显式 Tool 查询，避免泄露尚未进入的兄弟分支。健康、连接、队列和实例等现场状态由各责任的 read-only
Tool 查询。Contexture 的调用统计走运行时 Telemetry 旁路，不进入 MCP Disclosure。

## 4. 验证与索引

`uv run contexture check` 验证应用可编译；`contexture list/inspect` 检查树形接口；能力 manifest 编译器
验证 Distribution 的公开面。完整 Contexture 心智模型、四网关设计与 Host API 见上游 README。

代码锚点：`oc_app/bootstrap/application.py:46`、`oc_app/hosts/service/mcp.py:1`、
`oc_app/hosts/service/application.py:57`、`tools/distribution/compile_capability_manifest.py:1`、
`e2e/journeys/live-real-e2e.sh:1`。

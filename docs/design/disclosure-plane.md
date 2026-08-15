---
doc: design
title: "Disclosure Plane — DomainSurface、MCP Wire 与 Agent Profile 的分层披露"
status: current
summary: "语义发现、可调用线协议、Agent 身份说明和目标入口分四层披露；授权与数据可见性保持正交。"
canon: disclosure-plane
adrs: ["0115", "0101", "0100", "0091", "0095", "0094"]
last_reconciled: "2026-08-15"
---

# Disclosure Plane

## 0. 一句话

OC 不再用一份巨型 capability catalog 同时表示领域、Agent 身份和 MCP 线协议。四种消费者看到四份
各自稳定的投影，且每份都能追溯到源声明。

## 1. 四层披露

```text
Domain Manager
  └─ DomainSurfaceCatalog       领域有哪些实体、读写操作与 operator
       ├─ Brain SurfaceRegistry / McpClientManifest
       │                         Agent 实际可调用的 tools/resources/templates
       └─ Agent Profile System Profile
                                 如何理解和管理该领域

Team public API
  └─ Agent Profile Business Profile
                                 用户积累的业务角色与经验

Brain manifest + AgentProfileRelease
  └─ Distribution entrypoints / target package
                                 某只 Hand 最终看到的命令、Skill、Profile 与 MCP 配置
```

## 2. 各层契约

| 层 | Owner | 回答的问题 | 不回答的问题 |
|---|---|---|---|
| DomainSurface | `domain/` | 一级公民统一能做什么 | MCP 工具名、安装路径 |
| MCP wire | `brain-mcp/` | 线上实际暴露什么、schema 是什么 | Agent 人格与说明 |
| Agent Profile | `agent-profile/` | Agent 应知道什么、以什么身份工作 | endpoint、secret、vendor 文件 |
| Target disclosure | `distribution/` | 某 Hand 原生看到什么 | 领域源模型 |

旧 `.gen/domain-capabilities.v1.json` 已退役。当前领域发现产物是
`.gen/domain-surfaces.v2.json`，MCP 客户端契约是 `.gen/mcp-client-manifest.v1.json`。

## 3. 按需内容披露

常驻上下文只包含短描述、Resource URI/template 与入口说明；正文通过 MCP resource、Skill 或 ContextPack
按需读取。这样常驻成本随 Domain/Profile 数量增长，不随全部业务正文线性增长。

Agent Profile 可以引用 MCP 能力，但引用的是稳定 operation/resource identity；真正的 JSON Schema、URI 和
HTTP/MCP transport 由 Brain manifest 所有。Distribution 在打包时验证二者引用闭合。

## 4. 与权限正交

| 问题 | Owner |
|---|---|
| 默认告诉 Agent 什么 | Disclosure Plane |
| 能否调用某 operation | Brain authentication/authorization/policy |
| 能读取哪个 owner 的数据 | Domain/Storage visibility 与 custody |
| 本机安装哪些文件 | Distribution owned-file ledger |

未披露不等于禁止调用，已披露也不等于有权读取任意数据。不得用隐藏工具替代 authorization。

## 5. 漂移门

```bash
python3 domain/ops/compile-surfaces.py --check
python3 brain-mcp/ops/compile-client-manifest.py --check
python3 agent-profile/ops/compile.py --check
python3 distribution/package/build_release.py --check
```

每份发布物带 canonical digest 与 source/content digest；Distribution release 进一步锁定 adapter version 与
adapter digest，因此代码、说明和安装器任一变化都会产生新 release identity。

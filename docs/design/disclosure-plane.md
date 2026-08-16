---
doc: design
title: "Disclosure Plane — DomainSurface、MCP Wire 与 Agent Profile 的分层披露"
status: current
summary: "语义发现、可调用线协议、Agent 身份说明和目标入口分四层披露；授权与数据可见性保持正交。"
canon: disclosure-plane
adrs: ["0117", "0115", "0101", "0100", "0091", "0095", "0094"]
last_reconciled: "2026-08-16"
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

Brain manifest + AgentProfileRelease + EntrypointSpec
  └─ ResolvedProfile + ResolvedEntrypoint
       └─ InstallationPlan       logical views、operation filters、lifecycle、conformance
            └─ RenderedTree      某只 Hand 的命令、Skill、Profile 与 MCP 配置 bytes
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

常驻导航只包含有界 `discovery_description`、Resource URI/template 与入口说明；Profile/Entrypoint/Skill 正文
通过目标原生按需加载，Task/Card 材料继续由 ContextPack 投影。这样 L0 成本随短索引增长，不随全部业务
正文线性增长。

Agent Profile 可以引用 MCP 能力，但引用的是稳定 operation/resource identity；真正的 JSON Schema、URI 和
HTTP/MCP transport 由 Brain manifest 所有。Distribution 在打包时验证二者引用闭合。

Business connector 的 allow-list 也不以 wire name 穿过模块：Team 公共面投影稳定
`connector://<provider>/operation/<id>`，Brain connector manifest 持有该 ref 到真实 `wire_name` 的 binding。
Distribution entrypoint frontmatter 同样只声明 logical refs。

所有当前与未来 Hand 共享以下逻辑集合，而不是共享同一种文件格式：

```text
Installed   = target-applicable package capabilities
ProjectSet  = Installed ∩ current project squad
Advertised  = short(base entrypoints + ProjectSet profiles)
Disclosed   = base + selected Profile + selected Entrypoint + explicit expansion
Executable  = Disclosed ∩ Brain auth/scope/approval
```

`oc.target/2` 分项声明 profile/entrypoint discovery 与 body load、MCP registration/filter/schema defer、session
refresh、lifecycle、human status 和 usage receipt。`emulated` 必须命名 adapter；required `unsupported` 在 plan
阶段 fail closed。InstallationPlan 不含文件 bytes，RenderedTree 才含 target path/body/mode/owner。

当前 Codex/Hermes 的 cold/base operation filter 有原生落点；Claude Code 只有原生 schema defer，精确 filter
与 human status 均显式记为 `unsupported`。三端的同会话 `session_refresh` 也都暂为 `unsupported`。因此
“logical view 相同”已经有编译/测试保证，“每个生命周期状态都物理精确生效”仍是显式 degradation，不能把
Tool Search、静态 allowlist 或执行 gate 冒充热刷新。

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
python3 domain/compiler/build_surfaces.py --check
python3 brain-mcp/ops/compile-client-manifest.py --check
python3 brain-mcp/ops/compile-self-index.py --check
python3 agent-profile/ops/compile.py --check
python3 distribution/tests/selftest_v2.py
```

每份发布物带 canonical digest 与 source/content digest；Distribution release 进一步锁定 adapter version 与
adapter digest，因此代码、说明和安装器任一变化都会产生新 release identity。

---
doc: design
title: "team/ 顶层目录设计 — 纯业务经验 Domain"
status: current
canon: team-layout
domains: [team]
summary: "Team 保留 Business Role、Skill、Resource、Binding 与 Hand；System Profile、command、hook、安装和分发均由上层模块所有。"
adrs: ["0016", "0034", "0036", "0047", "0048", "0021", "0039", "0099"]
last_reconciled: "2026-08-15"
---

# `team/` 顶层目录设计

## 0. 一页结论

Team 是与 Goal、Project、WorkItem 等并列的 Domain。它保存用户长期积累的业务角色与领域经验，保留
Role / Skill / Resource / Binding / Hand 核心抽象。它不再承担 System Role 中转、MCP 注册、命令与
hook 声明、Agent 产物编译或安装。

```text
team/
├── core/             业务声明真相
├── api.py            稳定业务读门
├── catalog_api.py    Resource catalog 门
├── resolver.py       selector / binding / Hand 解析
├── manager.py        Domain Manager 薄适配
├── team-ops/         机械校验与契约自测
├── views/            roster / portal 读取视图
├── governance/       team-builder 运营与治理工具箱
├── eval/             Team 交付物评测
├── reference/        外部参考，不进入发布物
└── .gen/             可重建视图
```

## 1. 与四个上层模块的关系

```text
Domain Managers ──→ DomainSurfaceCatalog ──┬─→ Brain SurfaceRegistry/McpClientManifest
                                           └─→ Agent Profile System Profiles

Team public API ──────────────────────────────→ Agent Profile Business Profiles

Brain McpClientManifest ─┐
AgentProfileRelease ─────┴─→ Distribution ─→ CC / Codex / Hermes
```

Brain MCP 与 Agent Profile 平级：前者发布可调用的线协议，后者发布 Agent 身份和说明。Distribution 是
二者唯一共同下游。Team 不位于 Brain 前面，也不位于 Distribution 前面；它只是 Business Profile 的源。

## 2. 各目录职责

| 目录 | 所有内容 | 不所有内容 |
|---|---|---|
| `core/` | Role、Skill、Resource、labels、selector、binding、hand | command、hook、System Profile、安装路径 |
| `team-ops/` | schema/语义校验、契约与文档漂移自测 | 治理判断、target renderer、发布和 apply |
| `views/` | roster / portal 派生读取模型 | 写入、治理与安装 |
| `governance/` | Team 搜索、评估、路由观测、写入、维护与回流治理 | Agent Runtime 安装生命周期 |
| `eval/` | Team 交付物质量门 | Distribution 原生安装 conformance |
| `reference/` | 可追溯学习材料 | runtime package 内容 |

## 3. 依赖规则

- `team/core` 不导入其他一级模块；
- `team/api.py` 是下游读取 Team 的稳定边界；
- Brain 的业务 Team 工具可以调用 Team API，但 Team 不知道 Brain；
- Agent Profile 读取 Team API 并拥有 Business Profile parity 校验；
- Distribution 不读取 Team；
- Team 的 Domain Manager 继续满足 Domain 公共协议，已有派生关系不变。

## 4. 变更工作流

```bash
python3 team/team-ops/validate.py
bash team/governance/tests/selftest_lifecycle.sh
python3 agent-profile/ops/compile.py
python3 distribution/package/build_release.py
```

前三步分别验证领域真相、治理生命周期和身份发布；最后一步才形成可给 Hand 安装的制品。

## 5. 明确禁止

- 重新创建 `team/materialize/`；
- 把 Domain operator 复制为 Team 的 System Role；
- 把 CC/Codex/Hermes vendor schema 写进 Team；
- 从 Team 直接注册 Brain MCP 工具；
- 让 Team 写用户 home、改 Agent 配置或管理安装状态。

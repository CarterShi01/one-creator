---
id: "0117"
title: "Agent 接口采用双投影编译链：Brain MCP 与 Agent Profile 平级，Distribution 只消费两份发布物"
status: accepted
date: 2026-08-15
decision: "Domain 与 Team 持有源真相；每个 Domain 的公共 Surface 分别投影为 Brain MCP 机器调用面和 Agent Profile System 身份面，Team 只额外投影 Business Profile。brain-mcp/ 与 agent-profile/ 是平级一级模块，distribution/ 只消费 McpClientManifest 与 AgentProfileRelease，不读取上游源码。Team 保留 Role/Skill/Resource/labels/selector/binding/hand，System Role、command、hook、materialize/install 逐步迁出。"
why: "旧链路把 Domain 操作先反射进 Team System Role，再由 Team 物化 MCP、命令、Hook 和 Hand 文件，导致业务组织模型成为机器 API 的假上游，Team/Brain/安装代码双向对账且职责无法独立演进。MCP API 与 Agent 的角色说明其实是同一 Domain Surface 的两种平级投影；以稳定 OperationRef/ResourceRef 联结两份发布物，才能让 Team 保持业务经验域、让 Brain 独立守运行时安全、让 Distribution 专注目标适配和安装。"
design_refs: ["top-level-module-architecture", "agent-interface-compilation"]
deciders: [founder, architect]
tags: [architecture, domain, brain-mcp, agent-profile, distribution, team, compiler]
---

# 0117. Agent 接口采用双投影编译链

> **一句话（Y-statement）**：面对 Domain、Team、Brain MCP 与各 Hand 安装代码互相反射和对账的问题，
> 我们决定让 **Domain/Team 持有源真相，Brain MCP 与 Agent Profile 作为平级投影，Distribution 只消费
> 两份带稳定逻辑引用的发布物**，以获得单向依赖、可复现编译和跨 Hand 一致安装；代价是迁移期必须维护
> shadow release、兼容层与双读对账，且不能用一次目录搬迁完成。

## 决策

### 1. 固定三层依赖方向

```text
L0  Domain truth / Team business truth
                   │
                   ├───────────────┐
                   ▼               ▼
L1             brain-mcp/     agent-profile/
                machine API    agent identity
                   │               │
                   └───────┬───────┘
                           ▼
L2                    distribution/
                           │
             Claude Code · Hermes · Codex · future Hand
```

`brain-mcp/` 和 `agent-profile/` 位于同一层，互不生成、互不读取内部源码。二者都只读取目标无关的
Domain/Team 公共协议。`distribution/` 不再从 Team、具体 Domain 或 Brain 源码临时拼事实。

### 2. 两份发布物通过稳定逻辑引用汇合

Brain 发布 `McpClientManifest`，至少声明 MCP server、transport、tool/resource surface、认证契约与
对应的 `OperationRef/ResourceRef`。Agent Profile 发布 `AgentProfileRelease`，包含 System/Business
Profile、instructions、skills/resources、Hand applicability，以及它允许使用的同一组逻辑引用。

Distribution 只对这两份已校验发布物做：

```text
resolve → validate → render → package → publish → apply/reconcile
```

endpoint、凭据、目标文件路径和具体 Hand 实例属于 Distribution/部署时配置，不进入 Domain 或 Profile
真相。运行时授权、scope、approval、audit 仍由 Brain 执行；Profile 中的允许列表不是安全边界。

### 3. Team 回到业务经验 Domain

Team Core 的 `Role / Skill / Resource / labels / selector / binding / hand` 元模型保持不变。`hand` 继续表示
Business Role/Resource 对 Agent 生态的适用范围，并编译到 `AgentProfile.applicability.hands`；它不同于
Infra 中真实运行的 Hand/seat 实例。

逐步迁出的职责为：

- Domain 管理能力生成的 System Role/system skill；
- `command`、`hook` 这类目标 Runtime 表现形式；
- materialize compiler、target adapter、bundle、install 和 sync 实现。

Team 只额外编译 Business Profile；其他 Domain 直接编译 System Profile，不再先把管理能力注册为 Team
Role。这样 Team 仍是与 Goal、Project、WorkItem 正交的领域经验一级公民，而不是所有 Domain 的父容器。

### 4. Domain 派生关系采用兼容扩展

现有 `Citizen / Manager / OperationSpec / schema` 的 import 路径、concrete Manager 继承方式及
`<domain>/domain.yaml` 生成路径保持不变。`domain/` 增加 typed `DomainDefinition/DomainSurface`，用来统一
声明 identity、operations、resources、profile hint 和 exposure；它是现有元协议的增量，不是替代基类。

具体 `domain.yaml` 仍是派生生成物。Brain 与 Agent Profile 的编译器消费公共 Surface Catalog，而不直接
依赖各 Manager 的实现细节。

### 5. 迁移必须按可对账的 Wave 推进

每个新编译器先产生 shadow release，并与现有产物进行语义对账；只有离线 schema、determinism、契约测试、
安装隔离测试和真实 Hand E2E 同时通过，读路径才切换。切换后保留一个明确退役期限的兼容入口，禁止长期
双写。部署产物必须带 source revision、两份上游 release digest、目标 adapter version 和内容 hash，支持
原子 apply、reconcile 与回滚。

### 6. 2026-08-16 修订：披露契约属于既有 Distribution plan

大迁移后的渐进式披露不新增 `DisclosureRelease`、`DisclosurePlan` 或顶层 `disclosure/`。它补完本 ADR
已经规定的 join 与 Distribution 阶段：Agent Profile identity 增加有界 short discovery；Team connector
allow 经稳定 `connector://.../operation/...` 投影；Brain connector manifest 绑定 logical ref → wire name；
Distribution 自有 EntrypointSpec 声明 Profile/Operation/Resource refs。

编译边界固定为：

```text
AgentProfileRelease + McpClientManifest + EntrypointSpec
  → ResolvedProfile + ResolvedEntrypoint
  → InstallationPlan（logical disclosure / filters / lifecycle / conformance；无 bytes）
  → RenderedTree（paths / bytes / mode / owner）
  → package → apply/reconcile
```

三个当前 Hand 和未来 Hand 比较同一 `Installed → ProjectSet → Advertised → Disclosed → Executable`
逻辑集合与状态转换；文件名、宿主 system prompt 和原生 API 可以不同。客户端 filter 只优化披露与激活，
不能成为 Brain authorization/scope/approval 的替代安全边界。required capability 为 `unsupported` 时 plan
fail closed；`emulated` 必须命名 adapter 并写入 conformance/degradation receipt。

## 明确拒绝

| 方案 | 拒绝原因 |
|---|---|
| Domain → Team System Role → Brain MCP | 让组织经验模型成为 API 的假父层，造成循环引用和双重反射 |
| Agent Profile 直接包含 MCP endpoint/secret | 把可移植身份制品绑定到具体环境，并泄漏部署职责 |
| Distribution 直接遍历 Team/Domain 源码 | 安装结果不可由公开输入复现，模块边界形同虚设 |
| Brain 从 Profile 决定注册哪些真实工具 | 身份面反向控制机器面；安全边界和生成关系倒置 |
| 一次性删除 Team 旧物化链 | 无法对账现有 CC/Hermes 行为，也没有可验证回滚点 |

## Consequences

**收益**

- Domain 操作只声明一次，机器 API 与 System Profile 可以独立生成、统一对账；
- Team Core 不因系统管理面迁移而重写，Business Role 的经验模型和 Hand 适用范围得以保留；
- Brain、Profile、Distribution 都拥有清晰输入输出和可单测的确定性编译边界；
- 同一 Profile/MCP 逻辑可以适配 Claude Code、Hermes、Codex 和未来 Hand，不在源模型中复制目标细节；
- 安装、升级、漂移检测和回滚第一次能围绕 release digest 建立统一状态机。

**代价**

- 新增 `agent-profile/` 一级模块、公共 schema、发布目录和双制品 join；
- 迁移期存在新旧生成器并行与 compatibility facade，测试矩阵明显扩大；
- 现有 Team materialize、Brain 注册和 E2E fixture 必须按 Wave 重定向，不能只搬目录；
- `command/hook` 的所有权迁移会改变部分外部文件形态，需要 adapter contract 和真实 Hand 回归兜底。

## 不变量与完成判据

1. Team Core 除收窄 command/hook 和安装物化职责外，不改变 Role/Skill/Resource/selector/binding/hand 语义；
2. Goal/Project/WorkItem 等 Manager 的既有继承和调用路径兼容；
3. Distribution 构建能证明只读取两份发布物与显式部署配置；
4. Brain wire surface、Profile 引用和 Domain Operation Catalog 三方零孤儿、零悬空引用；
5. Claude Code、Hermes、Codex 的隔离安装、幂等更新、漂移修复和真实调用回归通过；
6. 老 materialize/install 入口退役后，仓库中不存在第二条隐式生产路径。

## Links

- 顶层定位：[`docs/design/top-level-module-architecture.md`](../design/top-level-module-architecture.md)
- 联合详细设计：[`docs/design/agent-interface-compilation.md`](../design/agent-interface-compilation.md)
- 全局实施计划：[`docs/briefs/agent-interface-compilation-implementation-plan.md`](../briefs/agent-interface-compilation-implementation-plan.md)
- 前序安装平面决策：[ADR 0055](0055-install-plane-client-server-distribution-and-materialize-engine-api.md)
- Domain 反射基线：[ADR 0103](0103-citizen-as-object-model-and-manifest-reflection.md)

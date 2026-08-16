---
doc: design
title: "Domain 模块骨架 — 公共协议统一，内部目录按生命周期选择"
status: current
summary: "Domain 不再强制 core/api/materialize/ops 四段同构；统一的是 Manager、DomainDefinition、DomainSurface 与校验契约。"
canon: declaration-modules
adrs: ["0113", "0112", "0103", "0102", "0101", "0073", "0076"]
last_reconciled: "2026-08-15"
---

# Domain 模块骨架

## 0. 结论

统一模块的正确位置是**公共接触协议**，不是强迫每个一级目录拥有同样的文件夹。Goal、Project、Team、
Memory 和 Infra 的真相与生命周期不同；它们都发布 DomainSurface，但可以选择不同内部结构。

## 1. 必须统一的部分

| 契约 | 作用 |
|---|---|
| `DomainDefinition` | identity、summary、truth owner、optional operator |
| `Manager` | typed read/write/transition/append/compile operation |
| `DomainSurface` | objects、operations、resources、operator 的 target-neutral IR |
| public API | 屏蔽具体存储与源文件格式 |
| validator | schema、invariant、代码锚与生成漂移 |

所有一级公民只通过这套协议进入 Brain 和 Agent Profile。

## 2. 可选的内部构件

```text
model.py            有 typed object/document 时使用
core/               有人手写 as-code 真相时使用
api.py              有领域消费者需要稳定读门时使用
materialize/        该 Domain 自身确有业务派生时使用
<domain>-ops/        有独立治理/运维生命周期时使用
.gen/               有需要提交和漂移检查的派生视图时使用
```

“业务物化”与“给 Agent 安装”必须区分。Project/WorkItem 可以在自己的 `materialize/` 生成业务工作空间；
Agent Runtime 的 profile、command、hook、package 和用户 home 写入统一属于 Distribution。

## 3. 当前分组

- Typed Manager Domain：Architecture、Goal、Infra、Project、Project Intent、Team、WorkItem；
- 轻量兼容 Domain：Desk、Memory、Notebook，暂经 v1 declaration adapter 汇入 v2 catalog；
- 共享协议：`domain/`，不拥有业务实例；
- 数据底座：`storage/`，不是业务 Domain；
- 运行应用：Brain、Runner，不伪装成 Domain truth owner。

## 4. 依赖方向

```text
concrete Domain → domain protocol
DomainSurfaceCatalog → Brain
DomainSurfaceCatalog → Agent Profile
Team public API → Agent Profile Business projector
Brain manifest + AgentProfileRelease → Distribution
```

禁止 concrete Domain 反向 import 任一上层，禁止 Distribution 读取 Domain/Team 源码。

## 5. 生成与治理

编译器要求确定性、幂等、单向；治理工具可以做判断、报告和建议，但不得偷偷改变发布物。派生物若作为
release 输入就必须 content-addressed，并由 `--check` 阻止漂移。

```bash
python3 domain/compiler/build_surfaces.py --check
python3 tools/verification/check_agent_interface_dependencies.py
```

Team 的受保护核心与具体目录见 [`team-layout.md`](team-layout.md)；完整三层架构见
[`top-level-module-architecture.md`](top-level-module-architecture.md)。

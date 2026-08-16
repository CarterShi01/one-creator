---
doc: design
title: "分发 — 把同一份发布物装进形态各异的 agent 生态"
status: current
canon: distribution
summary: "六段流水线把两份与目标无关的发布物装到 Claude Code、Codex、Hermes 上。目标能力被逐项声明为原生、模拟或不支持，安装是带回滚的文件事务，未知文件永不触碰。"
acceptance_questions:
  - "OC 装到一个 agent 生态里，中间经过哪几步？"
  - "不同 agent 生态能力不一样，这件事怎么被表达而不是被掩盖？"
  - "安装失败或装到一半中断了会怎样，用户自己的配置会不会被弄坏？"
  - "分发层能不能读业务代码，为什么？"
  - "第三方件放在哪，按什么分类？"
last_reconciled: "2026-08-16"
---

# 分发

## 这一枝解决什么问题

同一套能力要装进好几个 agent 生态，而它们的形态完全不同：有的支持插件清单，有的只认技能
文件；有的能按工具粒度过滤，有的只能全开或全关。

两种做法会出事。**一是取交集**——只用所有目标都支持的功能，结果是最强的目标被拉到最弱的
水平。**二是假装都支持**——用静态配置冒充热刷新之类，用户会在某个目标上遇到"看起来配了
但没生效"。

这里的做法是第三种：**逐项声明每个目标真实支持到什么程度**，不支持就明写不支持。

## 六段流水线

```
AgentProfileRelease + McpClientManifest + EntrypointSpec     ← 上游三份发布物
   ↓ resolve    跨发布物 join                distribution/resolve/release_resolver.py
   ↓ plan       目标策略 → InstallationPlan   distribution/plan/planner.py:18
   ↓ render     计划 → 目标原生的文件树
   ↓ package    确定性打包                    distribution/package/build_release.py:24
   ↓ apply      带回滚的文件事务              distribution/apply/transaction.py:15
   ↓ reconcile  体检与回滚
```

**`InstallationPlan` 里没有文件内容**，只有语义：披露了哪些视图、注册哪些工具、
每个视图的操作过滤、生命周期绑定、以及每项能力是原生还是模拟。
只有 `RenderedTree` 才有目标路径和字节。

每个包同时携带**计划摘要**和**渲染树摘要**两个指纹。
这样"渲染器改了"和"上游业务改了"不会被混成同一件事——
否则每次改渲染模板都会看起来像业务变更。

## 目标能力逐项声明

每个目标一份声明，如 `distribution/targets/claude-code.yaml`。十三项能力，
每项取 `native` / `emulated` / `unsupported` 之一：

| 能力 | Claude Code |
|---|---|
| profile / skill / entrypoint 的发现与加载 | native |
| MCP 注册 | native |
| **按操作过滤** | **unsupported** |
| MCP schema 延迟加载 | native |
| **同会话刷新** | **unsupported** |
| 生命周期绑定 | native |
| **给人看的状态** | **unsupported** |
| 用量回执 | native |

**三个目标的同会话刷新全是 `unsupported`**——没有哪个能真做到，所以三个都这么写，
不用静态配置冒充。

这份声明的价值在于**它让缺口可见且可计数**。一个 `unsupported` 是一条待办；
一个假装的 `native` 是一个用户迟早会撞上的谜题。

三个目标的形态差异：

- **Claude Code**：插件清单 + agents/skills/commands/hooks + MCP 配置。
- **Codex**：本地市场 + 插件清单；profile 与命令降级成技能，项目身份走插件钩子。
- **Hermes**：原生 provider profile；入口技能只装一份、由 profile 共享。

## 安装是一次事务

每个目标在 `~/.oc/installations/<目标>/<范围>.json` 记录**它拥有哪些文件**。

三条纪律：

- **未知文件默认不动。** 不在拥有清单里的东西一律不碰——用户自己写的钩子和配置不参与迁移。
- **先做目标原生的注册与校验，成功才提交。** 顺序反过来的话，一次失败会留下半装状态。
- **失败按待定回执精确回滚**，包括恢复原始配置。

这套设计的判据是：**这台机器上有用户自己的东西，而我们不知道那是什么。**
所以边界不是"我们小心一点"，而是"我们只动自己登记过的文件"。

[Runner](../glossary.md#runner) 是独立的不透明组件，只由显式命令安装，
**不随基础接入偷偷装上**——它会在这台机器上跑别的东西，不该是默认后果。

## 这一层不许读什么

[Distribution](../glossary.md#distribution) **不读** [Team](../glossary.md#team)、公民或 [Brain MCP](../glossary.md#brain-mcp)
的源码，也不部署任何内部服务，更不拥有 Runner 的源码。它只消费上游的发布物。

反过来，上游也不许知道目标路径与插件形状（见 [`../2-interfaces/interfaces.md`](../2-interfaces/interfaces.md)）。
**两边各自不知道对方，中间只有发布物**——这是加一个新目标只需要加一份目标声明的原因。

## 第三方件放哪

`external/` 装**预构建、只配置、不自己 build** 的三方件，按**执行层的功能角色**分六个区：

| 区 | 角色 |
|---|---|
| `cli/` | 命令行的手 |
| `mcp/` | 工具端点 |
| `router/` | 推理路由 |
| `gateway/` | 出站工具枢纽 |
| `connectors/` | 入站事件连接器 |
| `notebook/` | 知识库的壳 |

**分区判据是"跟谁同生共死"，不是"谁写的"**——所以自研的薄胶水也住在功能区里。
同一个角色永远同一个区，具体实现随时可换。这是"不锁死"在目录层面的落法。

## 自检

```bash
python3 distribution/package/build_release.py
python3 distribution/tests/selftest_v2.py     # 打包/安装/升级/篡改/回滚 契约
```

**篡改与回滚有专门的红绿例**，因为它们是那种平时跑不到、真出事时才用的路径。

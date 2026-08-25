---
doc: design
title: "分发 — 把宿主接到 OC App live endpoint"
status: current
canon: distribution
owns: [distribution]
summary: "Distribution 消费 capability manifest，只把一个 OC App MCP 注册、目标原生插件壳与薄 lifecycle adapter 装进 Claude Code、Codex、Hermes；安装与卸载由 owned-file ledger 做成可回滚事务。"
acceptance_questions:
  - "Distribution 唯一消费哪份上游发布物？"
  - "为什么 Profile、Skill、Tool 与正文不进入安装包？"
  - "Claude Code、Codex 与 Hermes 分别需要哪些原生引导文件？"
  - "安装失败或卸载时怎样保证不碰用户文件？"
  - "Runner 为什么不随基础接入安装？"
last_reconciled: "2026-08-25"
---

# 分发

术语：[Distribution](../glossary.md#distribution) · [Capability](../glossary.md#capability) ·
[OC App MCP](../glossary.md#oc-app-mcp) · [Hand](../glossary.md#hand) ·
[Runner](../glossary.md#runner) · [principal](../glossary.md#principal) ·
[Storage](../glossary.md#storage) · [Team](../glossary.md#team)

## 这一枝解决什么问题

Claude Code、Codex 与 Hermes 的插件发现、MCP 配置和 lifecycle 机制不同，但它们访问的是同一个
OC App live agent interface。Distribution 只解决目标宿主的引导与安装生命周期，不复制业务接口，
也不部署 OC App、Storage 或外部服务。

```text
.gen/oc-app-capability-manifest.v2.json
        │
        ▼
resolve ─► plan ─► render ─► package ─► apply / reconcile / uninstall
  一个       语义      目标原生     repo-less      owned-file
MCP server   计划      文件树       bundle         事务
```

## 唯一上游输入

`distribution/resolve/release_resolver.py:20` 验证 capability manifest 的 content digest，只取
`mcp-server://oc-app` 及其 endpoint。Role、Tool、Prompt、Resource 和 Team 能力由 OC App 在请求时披露，
不进入 Distribution 输入。

`distribution/plan/planner.py:23` 把 endpoint 和目标描述符编译成 `InstallationPlan`。计划只表达：

- 一个 MCP registration；
- session bootstrap、operation gate、interaction receipt 三种 lifecycle intent；
- 目标对 `mcp_registration`、`lifecycle_bindings` 的 native/emulated conformance；
- health 与 rollback 意图。

`profiles`、`entrypoints`、`content_placements` 与 `operation_filters` 均为空。计划没有文件 bytes；
目标路径与内容只在 `distribution/render/renderer.py:28` 生成的 `RenderedTree` 中出现。

## 三种目标原生壳

| 目标 | 安装内容 | lifecycle |
|---|---|---|
| Claude Code | `.mcp.json`、plugin manifest、hooks | native |
| Codex | local marketplace、plugin manifest、`.mcp.json`、session hook | emulated adapter |
| Hermes | home 级 `config.overrides.yaml` | native |

目标合同位于 `distribution/targets/*.yaml`。MCP token 只写成环境变量引用：Claude Code/Hermes 使用
`${OC_TOKEN}` header，Codex 使用 `bearer_token_env_var=OC_TOKEN`；包内不持有凭证。lifecycle adapter
只注入项目锚与短导航，不保存业务 Profile 或内部拓扑。

## 确定性包与安装事务

`distribution/package/build_release.py:24` 将 InstallationPlan、RenderedTree、apply/uninstall adapter 和
显式 runtime paths 编成 deterministic、repo-less bundle。plan digest 与 rendered-tree digest 分开，
因此语义计划与目标渲染的变化可独立识别。

每个目标在 `~/.oc/installations/<target>/<scope>.json` 记录 release、owned files 与待定回执。apply 的
顺序是 prepare → 目标原生校验/注册 → commit；失败按 receipt 恢复原文件与 adapter 状态。

卸载只删除 ledger 拥有的文件以及目标描述符逐条声明的 runtime paths：

- 未登记文件不动，非空用户目录保留；
- credential、session、memory 不归 Distribution 所有；
- symlink 只摘链接，不跟随目标；
- shared runtime path 等最后一个目标离开后才回收；
- 卸载器和 runtime-path 声明随安装包一起交付，可离线 leave。

Runner 是独立 opaque component，只由显式 runner install 流程安装；基础 join 不启动自动执行能力。

## 所有权边界

Distribution 可以读取 capability manifest 和自己的 target descriptor，但不导入 `oc_app/modules`、
不解释业务授权，也不判断 principal 是否可执行某个 Tool。运行时披露与授权始终在 OC App；目标宿主
只保存它原生需要的连接与 lifecycle 壳。

实现锚点：`distribution/resolve/release_resolver.py:20`、`distribution/plan/planner.py:23`、
`distribution/render/renderer.py:28`、`distribution/package/build_release.py:24`、
`distribution/model/installed_state.py:1`。

## 自检

```bash
python3 distribution/package/build_release.py
python3 distribution/tests/selftest_v2.py
python3 distribution/tests/selftest_uninstall.py
```

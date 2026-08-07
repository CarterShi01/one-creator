---
id: "0099"
title: "brain-mcp 目录按域重组"
status: accepted
date: 2026-08-08
deciders: [founder]
tags: [brain-mcp, architecture, domains, usecases, kernel]
decision: "将 brain-mcp 从 gate/intent/projection/native/serve/bridge/registry 等按机制分桶的布局,重组为 domains/app/kernel/usecases/offline/tests:域内承载不变量与 store/adapter,跨域写编排上提到 usecases,横切边界进入 kernel 并通过 app/wiring.py 端口注入,聚合和 HTTP 留在 app,离线任务进入 offline。"
why: "母文档已经确认旧布局的问题不是文件太多,而是轴选错:同一业务域散落在多个机制桶,一个改动要横穿 intent/native/projection/registry,同时 native 混合自持 store 与外部 adapter。按域重组让『改一件事,动一个目录』成为默认路径,并让四条结构不变量可由 selftest_architecture.py 机检。"
design_refs: ["brain-mcp-architecture", "control-plane", "storage-plane", "memory-plane"]
depends_on: ["0098", "0097", "0091", "0081", "0034", "0033", "0011", "0009"]
related_to: ["0096", "0089", "0086", "0062"]
project: "one-creator"
superseded_by: null
---

# 0099. brain-mcp 目录按域重组

## Context

`brain-mcp` 曾按机制分桶:`gate/` 管边界,`intent/` 管 MCP 意图,`projection/` 管人面投影,
`native/` 管 Hermes/DB/文件适配,`serve/` 管 HTTP,`bridge/` 管离线桥,`registry/` 管项目声明。
这个切法让 `project`、`memory`、`work` 这类业务概念横跨多处,而仓库其他顶层概念本身已经按域组织。

母文档 `docs/briefs/brain-mcp-restructure-spec-and-plan.md` 已把映射表和阶段计划固化,本 ADR 只记录
落地后的结构决策。

## Decision

1. 顶层使用 `domains/`、`usecases/`、`kernel/`、`app/`、`offline/`、`tests/`。
2. `domains/<d>/` 是承重层:域拥有本域不变量,并在域内放置自持 `store` 或外部 authority `adapter`。
3. 跨两个及以上域的写动作进入 `usecases/`,用例只拥有步骤顺序、失败补偿和跨域编排。
4. 身份、能力面、准入、出入境、审计、ref 与 DB 连接属于 `kernel/`。kernel 不 import domain;需要域数据时由 `app/wiring.py` 注入端口。
5. MCP 注册、HTTP routes、人面 snapshot 和 semantic projection 属于 `app/`。不在请求路径上的 dispatch/sourcing/housekeeping 属于 `offline/`。
6. 存量 Python 文件名保持不变,继续由 `_paths.py` 扁平加入 `sys.path`,避免目录移动变成 import 改名迁移。

## Consequences

- `docs/design/brain-mcp-architecture.md` 成为 brain-mcp 模块骨架的当前真相源。
- 旧的 `docs/design/brain-mcp-layout.md` 退役;历史由 git 保留。
- `selftest_architecture.py` 成为目录边界的防线:kernel 反向依赖、域间 import、空域和缺用例都要显式可见。
- `app/wiring.py` 是唯一知道 kernel 端口由哪个 domain 实现的 composition root。


---
id: "0149"
title: "Hermes 族及直接依赖闭包退出 OC Core"
status: accepted
date: 2026-11-06
decision: "Hermes 的 runtime、UI、client、build、五类实例、连接器、部署声明、Provider 专用 Profile、旧 Assistant facade 与迁移兼容资产全部由 hermes/ 外部 Agent 包拥有；OC Core 不构建、启动、发现、分发、调用或保存 Hermes 私有状态。Core 只保留公开业务合同、provider-neutral 的 Agent 报告事实，以及防止重新耦合的负向门禁。"
why: "OC 的商业终局是跨人、跨 Agent、跨机器的业务事实与自动化外环，不是 Agent Runtime。只把 hermes-agent 容器移出 Compose 仍会留下启动目录、Team Profile、MCP binding、Distribution target、Assistant relay、Home 迁移器和运维文档等隐式装配点，使 Core 继续依赖特定 Agent，无法证明可替换性或独立发布。"
design_refs: [system, application, modules, interfaces, runtime, delivery, data, operations, verification]
deciders: [founder, architect]
tags: [hermes, external-agent, core-boundary, dependency-closure, deployment, simplification]
project: "one-creator"
related_to: ["0008", "0125", "0141", "0142", "0143", "0148"]
---

# 0149. Hermes 族及直接依赖闭包退出 OC Core

> **一句话（Y-statement）**：在 Hermes 已被证明可以作为普通外部 Agent 经公开 OC MCP 工作、但 Core
> 仍散落其启动、Profile、MCP、分发和兼容装配的情况下，我们决定按依赖闭包而非目录名完成退出；以换取
> Core 可独立构建、部署和商业发行，接受 Hermes 需要拥有独立发布、配置、恢复和回滚合同的成本。

## 决策

1. `hermes/` 是仓库共置的外部 Agent 软件包，不是 OC Core 的顶层产品组件。它拥有自身源码锁、patch、
   Dockerfile、Compose、UI、client、Profile、connector、Home、私有 env、startup/operations/owner 声明、
   测试、部署和回滚手册。
2. “Hermes 退出”按直接依赖闭包判断，而不只匹配文件名。凡满足下列任一条件的资产都退出 Core：
   - 只有 Hermes 实例消费；
   - 含 Hermes endpoint、credential、Home、镜像、容器、principal 或 Provider 特例；
   - 为旧 Assistant/Notebook/Information/Cron/Team Hermes 提供 relay、provision、migration 或 UI；
   - 为旧 Assistant 会话提供语音录制、转写、合成、模型直连或 Panel relay；
   - 没有 Hermes 就不能通过 import、compile、startup、release 或 deployment。
3. OC Core 只保留 provider-neutral 的业务对象与公共 Agent 合同。Agent 可主动调用 OC MCP/HTTP，报告
   registration、capability、heartbeat、desired/observed state、lease、command ack、result 和 evidence；
   OC 不反向调用 Hermes、不导入其包、不扫描其 Home，也不把 provider-private Session 复制为业务真相。
4. Team Role/Skill 可以告诉 Agent“何时、为何、以什么安全约束使用某类工具”，但 Core 不保存 Hermes
   Profile 运行纪律，也不替 Agent 持有外部 MCP endpoint、credential、proxy session 或 provider health。
   Hermes 专用 Information/Notebook/Ambient prompt 随 Agent 包发布；通用 Personal/Consult/Discuss Role
   使用 `external-agent` 身份且不指定 Runtime。
5. 共享底座不能因历史上服务 Hermes 就一并删除，也不能借“共享”留住单消费者资产。DERP、Router、
   Playwright、AgentGateway 等只有存在已验证的非 Hermes consumer 才可在本阶段暂留；它们是否属于长期
   Core 由后续 ADR 独立裁决。本 ADR 不把“暂留”解释为终局认可。
6. 产品构建、Personal release、installer、Marketplace、Distribution target、Core startup catalog、
   owner matrix、deployed-unit declaration、Information topology、Hands adapter 和根 env 都不得装配 Hermes。
   对旧标识的拒绝、迁移档案和 append-only schema checksum 可以保留，但必须是负向门禁或只读恢复资产。
7. 迁移不删除现有 Home、Session、日程、credential、volume 或容器。部署先发布独立包并验证普通身份，
   再切 Core；失败可恢复旧独立栈。Core apply 禁止 orphan/volume cleanup 和隐式外部 Agent teardown。

## 可执行验收

- 在临时 source workspace 物理删除 `hermes/` 后，OC Application、目录、HTTP、MCP、产品 staging 和
  Personal release 门禁仍通过。
- Core Python/TypeScript 无 Hermes import、动态 import、source path、bundle signature 或专属路由。
- Cockpit 不再注册 `assistant_session`、`notebook_session` 或 `notebook=agent`；Notebook 只把不透明业务上下文
  交给通用外部 Agent 观察面，不在 Core 内恢复或索引 provider-private Session。
- Core 不再编译旧 `surfaces/assistant`、Speech HTTP/Module、Panel speech relay 或 `OC_SPEECH_*` 模型配置；
- Account/Authorization 不再公布或默认授予 `assistant.use`；旧数据中的同名 override 只作为无副作用的
  迁移输入被忽略，不能重新激活 Assistant runtime；
  仍有产品意义的 Provider 观察、Agent 自动化与 Information 连接分别归入各自中性产品域。
- Core 生成 Compose、启动目录、owner matrix、deployed units、env、Distribution 和产品 tar/image 中
  Hermes 文件数为零；旧 Assistant routes 返回不存在，而不是 unavailable relay。
- `hermes/` 自己的 source/layout、client、native instances、mock startup 和 integration tests 在不导入
  OC/Storage 私有模块的条件下通过。
- 部署证据必须分别记录：Core release、独立 Agent release、数据未删除、live health、公开 OC MCP 调用、
  rollback 路径。离线 PASS、容器 healthy 与业务闭环不能互相替代。

## 后果

- 好：OC 的 Agent 可替换性由可执行门禁证明，而不是 README 承诺；商业 Core 可以在没有模型、Hermes
  Home 或供应商 token 的环境中独立发布。
- 好：Hermes 仍可作为真实常驻 Agent 延续服务，并可独立升级或被其他 Agent 替换；迁移不强迫私人状态
  进入 OC 数据模型。
- 代价：Hermes 包需要自己维护 Profile、connector、部署、恢复与 live 验收；Core 不再提供隐式 provision。
- 代价：历史文档和兼容代码必须明确归档到外部包，不能继续作为当前 Core 设计或启动入口。
- 后续：AgentGateway、外部 MCP runtime、SkillOpt、模型 Router、OpenViking、Kanboard、Prefect、Omnigent
  的退出或降级顺序按商业能力 parity 分阶段决策，不在本次 Hermes cutover 中偷删仍被产品依赖的能力。

产品能力、开源组件裁决和后续瘦身顺序见
[`../research/oc-commercial-core-capability-and-slimming-research-2026-11-05.md`](../research/oc-commercial-core-capability-and-slimming-research-2026-11-05.md)。

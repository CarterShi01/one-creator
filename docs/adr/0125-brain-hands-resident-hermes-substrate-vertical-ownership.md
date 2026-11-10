---
id: "0125"
title: "Brain、Hands、Resident Hermes 与 Substrate 按产品责任垂直切分"
status: accepted
date: 2026-08-29
decision: "把 OC 的目标架构固定为三个产品责任域与一个共享技术底座：OC App/Brain 拥有业务意图、授权和验收并提供稳定的人/Agent 抽象；顶层 hands/ 拥有 Host、Harness、Session、placement、binding 与控制回执，Omnigent 是其当前 Provider；顶层 hermes/ 拥有唯一 Resident Hermes 的 Home、持续时间线、cron、IM 与操作面；顶层 substrate/ 拥有 Machine 目录和至少被两个产品域消费的共享技术能力。Operations 只维护跨 owner 的部署投影，ops/ 只装配、应用、观察和恢复。顶层 external/ 最终退役，不恢复顶层 infra/，来源和部署位置不再决定 owner。"
why: "Runtime、External、Infra、Operations 和 Ops 当前仍把产品抽象、第三方来源、状态 authority 与部署手段混在一起：OC Runtime Role 同时持有业务 orchestration 和 Omnigent 管理事实；external 按来源聚合无关组件；Machine、infra:// Deployed Unit 与 Infrastructure 页面共用一个词；Ops 内联多个 Provider 的实现与系统任务。只有按稳定产品责任和事实 authority 垂直切分，才能既保留 OC App 对人和 Agent 的统一抽象，又让 Hands、Resident Hermes 和共享底座独立演进。"
design_refs: []
deciders: [founder, architect]
tags: [architecture, vertical-slicing, hands, hermes, substrate, infra, external, operations, ownership]
project: "one-creator"
supersedes: ["0122"]
superseded_by: null
depends_on: ["0119", "0120", "0124"]
related_to: ["0113", "0117", "0121", "0124"]
---

> 2026-11-10 按 [ADR 0154](0154-agents-pull-work-under-a-lease-and-omnigent-exits.md) 修订：`hands/` 不再拥有 Host、Harness、Session 与 Omnigent Provider，只保留 Agent 种类目录与接入分档。

# 0125. Brain、Hands、Resident Hermes 与 Substrate 按产品责任垂直切分

> **一句话（Y-statement）**：在 Omnigent 已证明统一 Agent 运行平面的价值、但目录与状态 ownership 仍
> 按“都在 OC App”“都是 external”“都属于 infra/ops”横向聚集的背景下，我们决定按 **Brain、Hands、
> Resident Hermes、Substrate** 四种稳定责任重新垂直切分，放弃由源码来源、进程位置和常驻性推导
> ownership，以获得可替换 Provider、单一事实解释者和清晰部署合同，接受跨目录迁移、兼容窗口与数据
> cutover 的成本。

## 决策

1. **OC App / Brain 是产品语义门面。** 它拥有 Goal、Project、WorkItem、WorkPlan、WorkExecution、Team、
   Policy、Acceptance 等业务事实，并向人、交互 Agent、Runner 与 Resident Hermes 提供稳定抽象。稳定
   抽象可以位于 OC App，具体实现和运行管理不因此归 OC App。
2. **Hands 是一级产品责任域。** 顶层目录固定为 `hands/`；单个执行者仍称 Hand，整体称 Hands Plane。
   Hands 拥有 Host、Harness、Session、placement/allocation、业务 binding、Provider policy materialization、
   live control 与 reconcile。Omnigent 是当前 Provider，不是顶层产品名。
3. **WorkExecution 与 Hands 分权。** WorkExecution 决定为何执行、步骤顺序、租约、HITL、结果和验收；
   Hands 决定在哪里、以哪个 Harness、怎样建立和控制 Session。Runtime 中的 developer/reviewer/fixer
   orchestration 回到 WorkExecution；Session binding 和 Host link 的 canonical state 归 Hands。
4. **Resident Hermes 独立。** `hermes/` 拥有唯一常驻身份、Provider Home、SOUL/native memory、持续会话、
   cron、IM/webhook、Action Chat runtime 与 Hermes 专属操作面。普通 Hermes Harness Session 可以被 Hands
   管理，但不得冒充 Resident Hermes。
5. **Substrate 是共享技术底座。** 顶层目录固定为 `substrate/`，拥有 Machine catalog 及满足严格准入条件
   的 inference、tool access、connectivity、observability 等跨产品能力。它不是 `common/`，不形成统一
   业务 API，也不因一个进程“常驻”就收纳它。
6. **Infra 拆义，不恢复顶层目录。** `machine://` 保持稳定，Machine authority 从 OC App 提取到
   `substrate/machines`；OC App 保留 Infrastructure/Machine 查询 facade。Operations 中表示部署对象的
   `infra://` 迁为 `deployed-unit://`，Infrastructure 页面只是一份聚合 read model。
7. **External 按 owner 退役。** 第三方源码、版本 pin、配置模板、健康合同和恢复方式跟随实际 owner；
   `external/` 在全部组件归位后删除。来源是 provenance，不是 architecture boundary。
8. **Operations 与 Ops 不做产品 owner。** 各 owner 保存自己的运行描述；Operations 聚合跨 owner 的
   Deployed Unit/Expectation 投影；`ops/` 选择环境、生成装配、执行 prepare/apply/observe/recover。
9. **控制线不改变。** Workbench 的浏览器流量继续直达 Omnigent；Agent 的业务调用继续进入 OC App；
   Prefect 保留 durable flow authority，Kanboard 保留 Card/DAG，Omnigent 保留 Session live authority。
10. **迁移不采用大爆炸。** ownership、接口命名、数据表、进程位置和部署生成必须分波切换；兼容期允许
    旧 ref/route/config 读入，但不允许无期限双写两个 authority。

## 对既有决策的演化

- 本 ADR 完整取代 ADR 0122。它保留 Workbench 直连、Omnigent live authority、最小业务记录和 Resident
  Hermes 不变，但把原先放在 OC App Runtime Role 中的 Session 管理 owner 提升为独立 Hands Plane。
- ADR 0120 的三条“使用线路”继续成立；它们不是产品责任域。交互 Hand、Runner 和 Resident Hermes 都可
  消费 OC App，前两条还会消费 Hands。
- ADR 0120 §6 与 ADR 0121 §5 的部署动作仍成立，但 ownership 细化为：Hermes 系统 job 的 canonical
  declaration 归 `hermes/scheduling`，Ops 选择目标环境并 reconcile 到 Provider Home。
- ADR 0124 的独立 Architecture/Brain 披露面继续有效。本决策不把它并回 Runtime，也不恢复目录扫描式
  Architecture Role；但其显式 source contract 和责任树必须跟随本 ADR 的 Hands、Resident Hermes 与
  Substrate ownership，不能继续把具体 Session 管理描述成 OC App 内部实现。

## 后果

- 新增 `hands/` 与 `substrate/` 两个顶层 owner，并逐步退役 `external/`；不新增顶层 `infra/` 或
  `services/`。
- OC App 将失去 Runtime/Infra implementation ownership，但继续提供稳定的 Hands 与 Infrastructure
  产品 facade。
- Session binding、intent、Host link 与 orchestration 的数据需要一次受控迁移；Provider live state、
  transcript、terminal 和文件绝不迁入 OC 数据库。
- Provider-specific connector 不再允许停留在 `oc_app/platform`；它必须进入实际 consumer adapter 或
  owner-local SDK。
- 当前 `docs/design/` 只描述已落地事实。每个迁移波完成并验收后，同一波更新对应现状章节；目标设计与
  执行细节见 `docs/briefs/hands-substrate-vertical-architecture-detailed-design.md` 和
  `docs/briefs/hands-substrate-vertical-architecture-implementation-plan.md`。

> 注：这是决策档案；实施前的完整目标态位于 `docs/briefs/`，已落地现状仍以 `docs/design/` 为准。

---
id: "0119"
title: "L1/L2/L3 归还生态：执行接口收敛 ACP，运行时机制交给 Prefect，Task 存储/卡语义交给 Kanboard，自研只留产品语义"
status: superseded
date: 2026-08-24
decision: "把 `oc run` 与 WorkExecution 现在自扛的三类通用基础设施还给开源生态,自研只保留别人给不了的产品语义。① L1 执行接口收敛为 **ACP-only**:`runner/oc_runner/drivers/` 只留一个通用 ACP driver + bridge,per-agent 定制代码删除,新执行体=配置项。② L2 运行时机制(lease/checkpoint/resume/run 事件/HITL 挂起恢复)交给 **Prefect**(Apache-2.0、Python 原生、可复用现有 SQLite);`runner/oc_runner/{supervisor,policy,execution,hitl}.py` 与 WorkExecution 里的 `run.py/lease.py/events.py/mailbox.py` 的机制部分退役。③ L3 Task 存储与卡 CRUD/认领交给 **Kanboard**(MIT、原生 SQLite、官方 Python client);`backlog.py`(markdown 存储)、`cards.py`(卡实现)整体退役。④ 自研只保留一层薄 adapter:对外 MCP 契约面(`work_next/work_context/work_signal/work_alive/workitem_create/team_commit` + `kanban_tools`)、DAG 拓扑(有依赖边即拓扑)、验收/autonomy 产品规则、ACP↔HITL 翻译,目标 ≤600 行。⑤ cockpit 前端不变:继续用现有 React+cytoscape-dagre 板,Kanboard 以 headless 后端运行,其 PHP UI 弃用。"
why: "现在 WorkExecution ~4222 行 + runner 机制 ~600 行里,真正属于 OC 独有产品语义的只有 ~500 行;其余是当年没有真 kanban、没有 durable 引擎时被迫自建的存储层(backlog.md 当库)、乐观租约(lease F2 并发修复)、run 事件 outbox、HITL 状态机。这些当时是需求驱动、不是镀金,但今天已有成熟且许可宽松的替代:ACP 已是 25+ agent 的执行接口标准,Prefect 提供 durable 编排与 pause/resume,Kanboard 提供 SQLite 后端的卡与依赖存储。继续自维护这些通用轮子=纯负债。关键边界:三层归还的是**通用机制**,不是**产品语义**——DAG 推进判据、验收、autonomy、注意力队列语义仍归 OC。迁移最大风险不是选型,而是①对外 MCP 工具契约必须逐字段保稳,`/do`/`/next`/cockpit 零感知;②adapter 必须保持薄,严禁把退役的租约/存储/outbox 在 adapter 里重新实现——若 adapter 膨胀到四位数行,即为过度设计信号或发现了真正的护城河语义,需显式裁定。因此采用竖切验证 + 双读对账 + 契约冻结的渐进迁移,而非一次性替换。"
design_refs: ["task-automation-runtime", "work"]
deciders: [founder, architect]
tags: [architecture, execution, runner, acp, prefect, kanboard, durable-execution, migration, simplification]
project: "one-creator"
supersedes: null
superseded_by: "0154"
depends_on: ["0094", "0115"]
related_to: ["0092", "0093", "0116", "0117", "0118"]
kanban: ""
---

<!-- ADR-STATUS-BANNER:START (auto, gen-adr-index.py) -->
> ⚠️ **历史决策,已被取代([0154](0154-agents-pull-work-under-a-lease-and-omnigent-exits.md))——不代表现行设计。** **现状真相在 `docs/design/`,别把本文当 live 约束**(ADR-0023:ADR 是按需查的档案,不是推理上下文;当时对、今天未必)。
<!-- ADR-STATUS-BANNER:END -->

> 2026-11-10 由 [ADR 0154](0154-agents-pull-work-under-a-lease-and-omnigent-exits.md) 取代：Omnigent 与 Prefect 已删除，自动 Task 由 Agent 经 MCP 持租约领取；OC 不运行自动化。

# 0119. L1/L2/L3 归还生态,自研只留产品语义

> **一句话(Y-statement)**:在「WorkExecution/runner 里 90% 是当年没有真 kanban / durable 引擎
> 时被迫自建的通用轮子,而生态已给出许可宽松的替代」的 context 下,面对「怎么大幅降低自研维护量、
> 同时方便接更多 agent」的问题,我们决定 **把执行接口收敛到 ACP、把运行时机制交给 Prefect、把 Task
> 存储与卡语义交给 Kanboard,自研只保留 ≤600 行产品语义 adapter**;从而把通用基础设施还给生态、
> 只维护别人给不了的那部分,代价是迁移期必须冻结对外 MCP 契约、做竖切验证与双读对账,不能一次替换。

---

## 1. 背景:为什么现在能简化,以前不能

ADR 0094 把 runner 定为 ACP-first 的薄 glue,但当时:

- **没有真 kanban** → WorkExecution 只能拿 `backlog.md` 当存储层(`backlog.py` 601 行)。
- **没有 durable 引擎** → run 态/fencing/断线恢复只能自建(`run.py` 600、`lease.py` 471、`events.py` 413、`mailbox.py` 515)。
- **HITL 无标准挂起** → 自建 pending 状态机(`pending.py` 276)。

这些在当时都是**真实撞到的问题**驱动的(如 `lease.py` 是 2026-07-14 Mode B 实测两手并发领同一张卡后的 F2 修复),**不是过度设计**。但它们解的是**通用问题**,今天生态已有许可宽松的成品:

| 通用问题 | 当年自建 | 今天归还给 |
|---|---|---|
| 接不同执行体 | drivers per-agent | **ACP**(Apache-2.0,25+ agent) |
| run 态/fencing/断线恢复 | run.py/lease.py/events.py | **Prefect**(Apache-2.0,Python,SQLite) |
| 卡/依赖/认领/存储 | backlog.py/cards.py | **Kanboard**(MIT,SQLite,官方 Python client) |
| HITL 挂起/回填 | pending.py/mailbox.py | **Prefect pause/resume** + Kanboard 评论投影 |

**结论**:自研维护量的大头是通用轮子,不是产品语义。归还它们即可把 ~4800 行降到 ~500 行 adapter。

## 2. 选型裁定(含否决理由)

三条硬约束筛选:**复用现有 SQLite** / **Python 技术栈** / **UI 归 cockpit(不要它自带前端)** / license 在意。

| 层 | 选定 | License | 关键理由 | 被否 |
|---|---|---|---|---|
| L1 | **ACP-only** | Apache-2.0 | 多厂商标准,接 agent=配置项 | 自研 driver 协议(违背 0094) |
| L2 | **Prefect** | Apache-2.0 | 纯 Python、可跑 SQLite、社区最大 | DBOS/Hatchet(Postgres 必需)、Temporal(自建重服务)、Restate(BSL+额外二进制) |
| L3 | **Kanboard** | MIT | 原生 SQLite、官方 Python client、任意 metadata、最宽松许可 | Plane/Planka/Wekan/Taiga(PG/Mongo 必需)、Vikunja(AGPL) |

**实施修正（Gate-4 实测）**：Kanboard `updateTask` 没有 CAS/version 参数，故它不单独承担
原子认领。短事务由 Prefect global-concurrency limit `oc-work-claim=1` 定序：加锁→重读
Task/link 派生状态→写 running 与 flow UUID→释放。Kanboard 是 Task 权威，Prefect flow UUID
是执行/fencing 权威；这比假设一个不存在的乐观并发 API 更诚实。

**PHP 非议题**:OC 不写 PHP,通过官方 `kanboard` Python client(JSON-RPC,同步/异步)调用,Kanboard 作为 Docker headless 后端。纪律:**Kanboard 只当哑存储 + 卡 + 依赖 + 认领**,任何内部自动行为需求一律留在 Python adapter,永不写 PHP 插件。

## 3. 分层与职责边界(归还后)

```
/do /next               用户面:意图→WorkItem+DAG;注意力队列        —— 语义不变
OC MCP 契约面           work_next/context/signal/alive/workitem_create/team_commit + kanban_tools —— 逐字段保稳
oc-adapter(自研 ≤600)   DAG 拓扑 · 验收/autonomy · ACP↔HITL 翻译 · 契约映射
├─ Kanboard (L3)        Task 存储 · 卡 CRUD · 依赖边 · 原子认领 · 评论(HITL 人看投影) · SQLite
├─ Prefect (L2)         flow/run 态 · fencing · 断线 resume · pause 等 HITL · 事件
└─ ACP driver (L1)      一次 live agent run 的 message/tool/approval/clarify/respond
```

**三条不可混淆的真相线**(职责不得互相重造):

- **Task 真相**(WorkItem/卡/依赖/owner/验收)→ Kanboard(经 adapter)。
- **执行真相**(run_id/checkpoint/resume/HITL 挂起态)→ Prefect。
- **交互真相**(一次 agent run 内的对话)→ ACP。

HITL 的权威等待态在 **Prefect**;Kanboard 评论/blocked 只是给人在 `/next`/cockpit 看的**投影**;用户回答经 adapter 同时 resume Prefect flow。这修正了 0094 里"HITL 权威落 Kanban comment"的做法——现在权威归 Prefect,Kanban 只投影。

## 4. 不可破坏面(契约冻结)

迁移期间以下**逐字段冻结**,`/do`/`/next`/cockpit/其它 Hand 一律零感知:

- MCP 工具:`work_next` `work_context` `work_signal` `work_alive` `workitem_create` `team_commit`。
- `kanban_tools`:卡语义 18 + run 语义 9 + 混合 9,签名与返回形状不变。
- cockpit `snapshot.py` 读取的 read-model 形状不变。

adapter 的职责就是让这些契约在新后端上产出**字节级兼容**的结果。契约测试(见执行计划 §Gate-0)是每个阶段的准入门。

## 5. 自研保留清单(护城河 ≤600 行)

只保留别人给不了的:

1. **对外 MCP 契约面**(`role.py` 瘦身,~200):`/do`/`/next`/runner 的稳定入口。
2. **DAG 拓扑**(~60):从 Kanboard 依赖边拓扑出 ready 集——正如"有依赖就能算 DAG"。
3. **验收 / autonomy 产品规则**(~120):OC 独有的接受判据、自治级别。
4. **ACP↔HITL 翻译 + 落位策略**(~150):approval/clarify 形状映射、自动认领落位。

**膨胀即信号**:若 adapter 冲破 ~1000 行,停下裁定——要么在重造被退役的轮子(违纪),要么发现了 Kanboard/Prefect 装不下的真语义(那才是真护城河,单独记 ADR)。

## 6. 迁移策略(为什么不能一次替换)

- **竖切先行**:先用一张真卡端到端验证 adapter 能否用 Kanboard+Prefect 撑起契约,不接主流程。
- **双读对账**:切换期新旧后端并行,read-model 逐字段 diff,归零才切写。
- **契约冻结**:任何阶段不得改对外工具签名;先加兼容层,后迁实现,最后删旧码。
- **L2 先于 L3**:Prefect 先落地会把 run 态/HITL 从 WorkExecution 剥走,使 L3 要搬的存储层显著变薄——顺序错了会白搬。

详细阶段、门禁、回滚见 `docs/runbooks/0119-migration-acp-prefect-kanboard-plan.md`。

## 7. 后果

**收益**:自研 ~4800 行 → ~600 行;接新 agent=配置;不引入 Postgres(Prefect+Kanboard 皆走 SQLite),运维面不扩。

**代价/风险**:迁移期维护兼容层与双读对账;Kanboard webhook 粒度弱于 Vikunja(由"HITL 权威在 Prefect、cockpit 可轮询 Kanboard"化解);多一个 PHP 容器(headless,不写 PHP)。

**被本 ADR 修订的既有决定**:0094 中"HITL 权威落 Kanban comment、CLI/CC/Codex 直 spawn"改为"HITL 权威在 Prefect、执行体统一走 ACP";0094 的 pull runner 拓扑、Kanban 单一 Task authority、per-card run、预算/健康上浮**保留**。

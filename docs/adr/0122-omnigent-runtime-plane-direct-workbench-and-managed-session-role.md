---
id: "0122"
title: "Omnigent 成为 Agent 运行平面；Workbench 直连，OC 只编排受管 Session"
status: superseded
date: 2026-08-29
decision: "引入 Omnigent 作为 Hermes、Claude Code、Codex 等 Agent 的 Host/Harness/Session authority 与统一 Workbench。浏览器 Workbench 和 OC CLI Host 生命周期直连 Omnigent Server，不经 OC App；OC App 新增一级 Runtime Role，只为 OC 发起的自动化管理 Session，并保存最小 managed binding/host link。Agent 业务动作仍经 OC MCP。Prefect 保留 durable flow authority，Kanboard 保留 Card/DAG，Resident Hermes 保留 Home、cron、IM/webhook 与实时响应。Activity/Hand/Machine 只把 Agent 运行现场字段改为 Omnigent provider-backed read，业务声明和非 Agent Infra 仍归 OC。"
why: "OC 已有交互 Hand、自动 Runner、Resident Hermes 三条线路，但真实 Host/Harness/Session 分散在 Activity 探针、静态 HandSeat、Runner Gateway 和各机器终端中，用户需要登录机器切换，人工与自动执行也重复建设。Omnigent 已提供跨 Agent 的 Host daemon、Session runtime、terminal/files/diff/approval 和 PC/mobile Workbench。若让所有操作经 OC App，会把业务大脑变成高频 runtime proxy；若完全绕过 OC，又无法让 WorkItem/Role/Prefect 统一编排 Session。将人面直连与 OC 受管 Session 管理分线，可以复用开源运行平面，同时守住 OC 业务 authority。"
design_refs: [flows, topology, collaboration, governance, cockpit, runner, integrations, authorities]
deciders: [founder, architect]
tags: [omnigent, runtime, session, workbench, runner, prefect, hand, cockpit, provider-boundary]
project: "one-creator"
supersedes: null
superseded_by: "0125"
depends_on: ["0048", "0119", "0120"]
related_to: ["0113", "0115", "0117", "0118"]
---

<!-- ADR-STATUS-BANNER:START (auto, gen-adr-index.py) -->
> ⚠️ **历史决策,已被取代([0125](0125-brain-hands-resident-hermes-substrate-vertical-ownership.md))——不代表现行设计。** **现状真相在 `docs/design/`,别把本文当 live 约束**(ADR-0023:ADR 是按需查的档案,不是推理上下文;当时对、今天未必)。
<!-- ADR-STATUS-BANNER:END -->

# 0122. Omnigent 成为 Agent 运行平面；Workbench 直连，OC 只编排受管 Session

> **一句话（Y-statement）**：在 OC 已固定三条使用线路、但 Agent 运行现场仍散落在多台机器和多套胶水
> 中的背景下，面对“怎样统一人工与自动 Session，又不让 OC App 变成万能代理”的问题，我们决定让
> **Omnigent 拥有物理运行现场，Workbench 直连其 Server；OC Runtime Role 只管理 OC 发起的 Session
> 意图和业务绑定**，以获得统一工作台和 provider-neutral 编排，接受新增独立 Server/Host、身份映射和
> Alpha 上游升级门禁的代价。

## 1. 运行平面位置

Omnigent 拥有 Agent execution Host、Harness 可用性、Session、workspace/worktree、terminal、files、
transcript、usage 和 live control。OC App 继续拥有 Goal、Project、WorkItem、Team Role/Profile、自治、
验收和长期上下文；Prefect 拥有 flow attempt、retry、suspend/resume/checkpoint；Kanboard 拥有 Card/DAG。

ACP 不再是 OC Runner 永久产品边界，而是 Omnigent 可选择的一种 Harness 协议。native、SDK/headless 和
ACP Harness 都可以实现同一个 Omnigent Session 合同。

## 2. 三条网络与控制线

1. **Workbench 线**：Cockpit 只承载导航壳和 iframe；Browser → Omnigent Server 独立 origin 直连。
   chat、terminal、files、diff、approval、steer、interrupt 和人工 Session CRUD 不进入 Cockpit
   Gateway/Panel，也不进入 OC App。Omnigent 自己的 TLS ingress 不属于 OC 应用代理。
2. **OC 管理线**：Prefect Runner、Agent 或未来 Flow → OC Runtime Role → Runtime Provider → Omnigent
   Server。这里只处理 OC 主动创建、绑定、interrupt、archive 或 delete 的 managed Session，以及 Host
   pair 时一次性的显式 Host/Machine identity link；日常 Host status 和 Workbench 操作不经 OC App。
3. **业务能力线**：任何 Session 中的 Agent → Contexture MCP → OC App。绕过 OC 的只是运行控制中转，
   不是业务授权和业务真相。

Omnigent Server 与 OC App 是并列服务，分别部署、备份和升级。任一方不得读取另一方数据库；集成只走
公开 HTTP/SSE/WS/MCP seam。

## 3. Runtime Role 与最小持久化

Runtime 是 Contexture 一级 Role，因为“按 Role/WorkItem/Card 编排 Session”已经成为 OC 的稳定产品能力，
不能散落在 Runner 或 Cockpit 脚本中。每个 Session 本身不是 Contexture Role。

OC 只保存：

- `ManagedSessionBinding`：provider session ref、owner、业务 refs、executor/placement intent、AgentSpec 与
  policy revision、idempotency key、relationship、控制 receipt；
- `RuntimeHostLink`：provider host ref 与 `machine://...` 的显式映射。
- `RuntimeSessionOrchestration`：多 Session 的 Role 顺序、binding parent edge、outcome/evidence digest 与独立
  WorkItem acceptance receipt；不保存任何 Session 正文。

OC 不保存 Session live status、last activity、terminal bytes、文件镜像、transcript 或绝对 workspace path。
`requested|bound|released|gone` 只描述 OC 与 Session 的关系；running/idle/failed 始终从 Provider 读取。

人工从 Workbench 创建的 ad-hoc Session 默认不建 binding。只有 founder 显式 bind 或 OC 自动 create 后才进入业务
编排。create 必须使用稳定 idempotency key；Provider 成功而 OC 提交失败时由 reconciler 收养带 OC intent
tag 的 orphan，绝不自动收养普通人工 Session。固定上游尚无原子 create idempotency，OC 以 durable send
fence 保证最多一次 POST；无法收养的结果保持 unknown，生产自动 create 必须等待上游原子 result gate。

## 4. Agent 运行真相迁移

迁移按字段进行：

- Session、Host online、Harness 安装/版本/登录可用、usage、capacity 来自 Omnigent；
- Activity 退为 join Provider inventory 与 OC WorkItem/Card/Role 的业务 panorama，不再持久化已纳管 Host
  的同源 heartbeat/session inventory；
- Team/WorkItem 保留 executor allow/preference 和 Role placement；可调度性是 OC policy 与 Omnigent fresh
  capability 的交集；
- OC Infra 保留 Machine owner、trust zone、platform、recovery 和非 Agent 组件健康；Omnigent Host 不能
  替代数据库、网络、Storage、DMZ 等机器事实。

Provider 不可达时读面必须显示 `unavailable/unknown`，不能用旧 Activity cache 冒充实时状态。

## 5. Resident Hermes

Resident Hermes 继续拥有唯一 Provider Home、SOUL/native memory、cron clock、IM/webhook adapter 和常驻
事件循环。首轮 Omnigent 接入不改变 Cockpit Action Chat → AgentRun → Hermes Gateway 链路。Hermes 可以
同时作为普通 Omnigent Harness，但不能因此创建第二个 Resident 身份或 Schedule authority。

以后若把 Resident 单次 run 投影进 Workbench，必须以 native session continuation、Home identity、cron、
真实 IM 和 Action Chat 全部保真为硬门；失败就维持现有 Adapter 并存。

固定 `8ad8c7bd7` 不满足该门：`hermes-native` 由 Omnigent runner 创建 tmux 和 per-Session
`HERMES_HOME`，cold resume 会再启动 Hermes；import API 也不支持 Hermes attach。普通 Hermes Workbench
Session 因此不等于 Resident。没有公开 observer-only attach seam 和 Resident 同一性收据时，不实现字符串式
“投影”，也不改变 AgentRun/Action Chat/Schedule/IM 路径。

## 6. 前端与上游政策

Cockpit 增加一级 Workbench。Pilot 已选择**跨 origin 的官方 Web iframe**：Cockpit 只读取
`VITE_OMNIGENT_WORKBENCH_URL`，并提供独立打开 fallback；Browser 直接访问该 URL。生产推荐把 Cockpit 与
Omnigent 放在同一 site 的兄弟 HTTPS 子域，分别建立 session。以后只有 iframe 的能力/体验确实不足时，
才评估固定 commit 的官方 `OmnigentApp` embed 或隔离 micro-frontend。Panel 不增加
terminal/chat/file proxy，也不重写一套 Omnigent UI。

集成依次使用官方配置、REST/SSE/WS/Python client、Agent YAML/policy/MCP、Host/Runner 和 embed seam。
禁止 import 私有模块、读写 Omnigent DB、复制 `web/src` 或长期维护无升级门禁的 fork。生产只使用固定
commit/image digest，并以 API/schema/embed diff、真实三 Harness 和三条 OC golden journey 守升级。

## 7. 验收

- Workbench 的 Session 网络流量不出现 OC App；Session 内业务写仍只到 OC App。
- 同一人工 Session 能在本机、Cockpit PC 和手机继续，Hermes/Claude Code/Codex 平级可用。
- 同一自动 create intent 在超时、重试、OC/Runner 崩溃后最多产生一个 Provider Session。
- OC Object DB 中没有 Session live status、transcript、terminal 或文件副本。
- linked Host 的 Agent runtime truth 只来自 Omnigent，并携带 source/observed_at/availability。
- Prefect worker/server 重启后 flow 可恢复；Kanboard/WorkItem 完成语义不变。
- Resident Hermes 的 Action Chat、真实 IM、Schedule 和 Home identity 无回归。

详细目标与机械步骤分别见
[`omnigent-runtime-plane-detailed-design.md`](../briefs/omnigent-runtime-plane-detailed-design.md) 和
[`omnigent-runtime-plane-implementation-plan.md`](../briefs/omnigent-runtime-plane-implementation-plan.md)。

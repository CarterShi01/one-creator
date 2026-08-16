---
doc: product-execution-plan
title: "历史产品执行计划 — 生命周期界面 + 已退役 Task Plane P0–P8"
status: superseded
date: 2026-07-28
design: "PRODUCT-DESIGN.md"
task_authority: "superseded by one-creator docs/design/1-citizens/workitem.md + ADR 0081"
branch: "per-phase worktree"
worktree: "do not reuse the completed intent-lifecycle worktree"
superseded_by: "ADR 0079 terminal Function Calling migration"
---

# OC Cockpit 产品重构执行计划

> **历史实施计划。** P0–P8 的产品/Task Plane 验收记录仍有效；其中两阶段 ask、JSON prompt compiler、
> 浏览器 BotRun 与 AI typed-patch 创建路径已由 ADR 0079 取代；本地 A2A Task Plane 又由 ADR 0081
> 的 WorkItem × Hermes 单 authority 模型取代并物理删除，不得按本文继续扩展。

## 0. 实施原则

1. **先重组产品,再补能力。** 第一阶段只重排现有页面与入口,用真实现有数据验证 IA,不先造 Run 系统。
2. **先契约,后组件。** LLM 输出、命令草案、Task 与回执都先有 discriminated union,前端不解析散文猜状态。
3. **先投影,不持真相。** 能由既有 snapshot/card/event 确定性派生的就在 panel 投影;不能派生就停下回源头补。
4. **每阶段可独立验收。** 不等待 Runs/Records 全部建成才验证新 Shell 与双层咨询。
5. **写动作必须显式确认。** LLM 只编译草案,确定性 validator 与私域工具才执行。
6. **不在本分支修改 `one-creator`。** 发现跨仓缺口先记录接口需求,另开 one-creator brief/分支。
7. **A2A core 不在本仓镜像发明。** Cockpit 只定义人分辨率 TaskProjection;私域输入契约镜像
  one-creator 生成物,OC extension 字段/状态映射不得在 Panel 自创。

## 1. 仓库责任

### 本分支直接实现

```text
oc-cockpit/
  contract/   人分辨率交互 / Task / Receipt 投影契约
  panel/      本地 LLM · 分诊 · 草案编译 · 隧道调用 · read-model
  web/        Shell · 页面 · Intent Rail · 交互状态
  gateway/    原则上不动;仅在明确需要开放既有私域路由时改 allowlist
```

### 只记录依赖、不在本分支实现

```text
one-creator/
  brain-mcp/  新控制工具 / card-run-event 字段 / correlation 持久化
  projection/ 新源字段与出境白名单(`brain-mcp/projection`)
  goal/       area / goal 权威声明
  project/    project 权威声明
  team/       team 权威声明
  memories/   runlog / memory 正文与上浮门
  task/       A2A Task 协议/extension/materialize
  infra/      task-backend provider 与健康
```

## 2. 里程碑总览

| 阶段 | 目标 | 是否只改 oc-cockpit | 完成判据 |
|---|---|---|---|
| P0 | 钉契约与 fixture | 是 | 类型、状态机、负例先成立 |
| P1 | 新 Shell + 四页面骨架 | 是 | 收件箱可用,四域进入地图,旧能力零丢失 |
| P2 | 双层咨询 Intent Rail | 是 | 快速回答/私域咨询可显式选择且来源可见 |
| P3 | 现有声明动作草案 + 回执 | 是 | area/goal/project/team/memory 可预览、确认、收到真实结果 |
| P4 | Runs read-model 与派/控 | **P4A–P4D 已实现** | 只读投影 Hermes;单卡可确认落板;依赖邻域可深链 |
| P5 | Records 与记忆接缝 | **P5A–P5C 已实现;全局上浮门延期** | 回执可审计,记忆不吞 runlog |
| P6 | 合作伙伴分辨率 + 手机 | **只读 baseline 已实现** | 服务端按 scope 编译,手机三项底栏 |
| P7 | Task Plane consumer migration | **跨仓实现完成,尚未部署** | tasks-first、runs fallback、旧深链兼容、partner 无泄漏 |
| P8 | Task receipt / Artifact / Memory closure | **跨仓实现完成,写闸默认关闭** | metadata-only、Task 结果优先、人写结论反链 receipt |

当前状态(2026-07-28):**P0–P3 已提交(`6fc1c11`)**;P4A 私域 Runs 读面已在 one-creator
分支提交(`9f0d24e`);P4B 运行页已提交(`66df345`);P4C 已提交(`270cef0`)。
P5A 权威 Records 索引与 P5C 终态 Run 回执已在 one-creator 分支重放到最新 master
(`acdd8b6`);P5B 读面与回答/变更/落卡审计已实现。P4D Run 详情已实现真实
前驱/当前/后继邻域与深链。P5C 已闭合“完成回执 → project memory 候选 → 人写结论并确认 →
memory 回执反链原 Run”。没有建立本地数据库、第二套看板或 runlog 正文仓。
P6 已实现 partner 独立账号、服务端 project scope、snapshot 快答与手机三项底栏;partner mutation/
私域 profile 咨询保持 fail-closed,等待未来显式审批/授权契约,不借 founder 工具面直接应用。
P7 已完成 one-creator `BrainSnapshot.tasks`、dual contract、Panel TaskProjection/partner scope、
Web tasks-first/opaque Task 深链与旧 Run 深链 resolver;`runs` 继续双出作为 fallback。尚未部署,
P7.5 连续观察与退役门未触发。
P8 已完成 `type=task` Record 消费、Task/Artifact refs 展示与 completed Task → project memory 候选;
正文仍由人填写,source 反链 `records://task:<id>`。私域写闸 `OC_TASK_RECEIPTS_ENABLED` 默认 0,
必须先部署 reader/Panel/Web 再开启。

## 3. P0 — 契约先行

### 3.1 新增契约

建议新增:

```text
contract/interaction.ts   InteractionResult / CommandEnvelope / ContextRef
contract/run.ts           RunProjection / RunNode / RunEvent / BallHolder
contract/receipt.ts       ReceiptProjection / ChangePreview / EvidenceRef
```

核心闭集:

```ts
type InteractionResult =
  | AnswerResult
  | ChangeDraftResult
  | RunDraftResult
  | RouteResult
  | ClarifyResult;

type BallHolder = "human" | "system" | "external" | "none";

type RunState =
  | "needs_human"
  | "running"
  | "waiting_external"
  | "stalled"
  | "completed"
  | "failed"
  | "canceled";
```

### 3.2 与现有契约的关系

- `contract/cockpit.ts` 继续拥有主 read-model;P1 不强行把 Runs/Records 塞入现有快照。
- `contract/consult.ts` 保留 profile/task/scope 安全闭集,只新增人读模式字段时也不得扩大私域白名单。
- `contract/intent.ts` 继续镜像私域 intent 权威;`CommandEnvelope` 不替代它。
- `InteractionResult.change_draft` 最终必须编译成现有 `IntentRequest`,并过 `panel/src/intents.ts::accept()`。

数据流钉死为:

```text
LLM candidate(untrusted)
  → panel schema parse
  → CommandEnvelope(UI 语义,不落盘)
  → panel 确定性编译 IntentRequest(wire 语义)
  → accept() 早失败
  → web 只拿 sanitized preview
  → 人确认
  → panel 对同一 IntentRequest 重新 accept()
  → 私域权威 validator + apply
```

转换逻辑只住 `panel/`,不住 `web/`;Web 不得从自然语言自行拼 `IntentRequest`。

### 3.3 Fixture

给每种结果至少一正一负:

| 类型 | 正例 | 必备负例 |
|---|---|---|
| answer | snapshot / profile 各一 | 来源缺失拒绝 |
| change_draft | goal upsert | 带 budget/status 显式拒绝 |
| run_draft | 有 success + constraints | 缺归属或完成判据 → clarify |
| route | 有 destination + guide | 无目的地拒绝 |
| run | human/system/external 各一 | null 不能变 0、无事件不能伪造进度 |

### 3.4 验收

```powershell
cd contract
npx tsc --noEmit
```

若 `contract/package.json` 没有独立 typecheck 脚本,用现有 panel/web 构建作为消费方契约检查,不临时造第二套工具链。

## 4. P1 — Shell 与页面重组

### 4.1 路由模型

新顶层路由:

```text
?v=inbox                 收件箱(兼容旧 home)
?v=runs                  运行列表
?v=run&run=<id>          Run 详情
?v=records               记录
?v=map&kind=goals        地图 / 目标
?v=map&kind=projects     地图 / 项目
?v=map&kind=team         地图 / 团队
?v=map&kind=infra        地图 / 基础设施
?v=onboarding            接入
```

兼容纪律:

- 旧 `?v=home` 解析为 `inbox`。
- 旧 `?v=goals|projects|team|infra` 解析为对应 `map&kind=`。
- 第一版只做解析兼容,不要求立刻为旧 URL 做重定向;后退/前进必须保持可用。

### 4.2 预计文件

```text
web/src/nav.ts                         新 lifecycle nav + map kind
web/src/url.ts                         旧 URL 兼容
web/src/components/Shell.tsx           页面编排
web/src/components/LeftRail.tsx        三组导航
web/src/components/MapDomain.tsx       包装四个现有域
web/src/components/RunsDomain.tsx      P1 空壳/fixture
web/src/components/RecordsDomain.tsx   P1 空壳/fixture
```

现有组件不重写:

```text
MessageDeck.tsx   → Inbox 内容
GoalDomain.tsx    ┐
ProjectDomain.tsx ├→ Map 四个 kind
TeamDomain.tsx    │
InfraDomain.tsx   ┘
```

### 4.3 P1 不做

- 不假造真实 Run。
- 不把消息复制成 Run。
- 不给 Records 塞浏览器 localStorage 假历史。
- 不重写四域内部视觉;先验证新的顶层结构。

### 4.4 P1 验收

1. 默认仍落收件箱,现有队列/列表/分诊全部可用。
2. 目标/项目/团队/基建从“地图”进入,URL 可收藏、后退可还原。
3. 旧深链仍能打开等价页面。
4. 窄屏导航不溢出;Intent Rail 收起时主区不留大空洞。
5. 现有 e2e 行为断言继续通过;视觉基线只更新因 Shell 重组必然变化的页面。

## 5. P2 — Intent Rail 与双层咨询

### 5.1 目标

把现有 `ChatRail` 从“统一聊天外观”升级为“来源可见的意图入口”,但不改变已验证的两阶段 bot 内核。

### 5.2 Panel 侧

预计文件:

```text
panel/src/ask.ts       接受 mode:auto|snapshot|project-review|team-consult|infra-manage
panel/src/server.ts    请求 schema 与错误映射
contract/consult.ts    mode/profile/task 的 TS 闭集镜像
```

路由语义:

| mode | 行为 |
|---|---|
| auto | 现有 LLM triage:metadata 可答则直答,否则 profile_ask |
| snapshot | 跳过 triage,强制本地 LLM 只读快照 |
| project-review | 固定映射到 project-learner,task 由闭集选 |
| infra-manage | founder 显式固定映射到 infra-manager/manage;成功后失效快照缓存 |
| team-consult | 固定映射到 team-consult,task 由闭集选 |

用户不能提交任意 profile 字符串。人读 mode 在服务端映射到现有常量闭集。

### 5.3 Web 侧

预计文件:

```text
web/src/components/ChatRail.tsx        先内部重命名语义,避免大规模机械改名
web/src/components/ConsultMode.tsx     模式 segmented control/menu
web/src/components/AnswerProvenance.tsx
web/src/api.ts                          mode + InteractionResult
```

UI 要求:

- 每条回答显示 `仅快照` 或 `profile/task`。
- `auto` 正在穿透 profile 时先显示“正在请项目复盘”,不能 180 秒只写“思考中”。
- profile 失败降级必须在答案正文之前明确提示。
- 快速答案提供“深入看”;profile 答案提供“按这个做”,后者只生成草案。
- 历史仍只存 sessionStorage,不回灌给 profile。
- P2 的上下文 chips 只显示既有 `view + selection`:页面 chip + 至多一个选中对象 chip。
  多对象手工添加延期,避免在没有 `ContextRef[]` 权限契约前造一套隐形上下文篮子。

### 5.4 P2 验收

- `snapshot` 模式在 profile 故障时仍可答。
- 显式项目复盘不能被 LLM 改派给 team-consult。
- 非法 mode / profile / scope 在 panel 早失败,私域仍二次拒绝。
- UI 能区分快照回答、profile 回答、降级回答三种证据边界。

## 6. P3 — 声明动作草案与变更回执

### 6.1 范围

第一批只覆盖已有、权威路径明确的五类 intent:

```text
area / goal / project / team / memory
```

不在 P3 做 board 控制与复杂 `/work plan`;那属于 Run。

### 6.2 编译链

```text
自然语言
  → 本地 LLM 输出 CommandCandidate(JSON)
  → contract schema parse
  → 缺字段则 ClarifyResult
  → 编译成 IntentRequest
  → panel/src/intents.ts::accept() 早失败
  → 前端显示字段级预览/diff
  → 人确认
  → 现有 /api/intent / 隧道权威工具
  → 返回 ChangeReceipt
```

### 6.3 安全

- LLM 不得构造 `budget / status / exposure` 成功路径;出现即显式红色拒绝。
- 新建对象缺 area/slug/content 等权威必填项时问人,不猜。
- `before` 拿不到时显示“将写入以下字段”,不能伪装成完整 diff。
- 提交按钮旁标明结果是“即时应用 / 待权威确认 / 路由”,以真实工具语义为准。

`before` 的四种情况必须区分:

| 情况 | 预览措辞 |
|---|---|
| 对象确定不存在 | “将新建”,不存在不是空对象 |
| 对象存在且字段可读 | 完整字段 diff |
| 对象存在但该字段从未声明 | `未声明 → 新值`,不是 `null → 新值` |
| 读取失败/无权限/源失联 | “旧值未知,将写入以下字段”;默认禁止高风险覆盖,要求重试或显式二次确认 |

### 6.4 预计文件

```text
contract/interaction.ts
contract/receipt.ts
panel/src/interaction.ts          LLM candidate → typed result
panel/src/server.ts               /api/interaction/compile + confirm 路径
web/src/components/ChangeDraft.tsx
web/src/components/ChangeReceipt.tsx
web/src/components/IntentComposer.tsx  复用字段控件,不平行再造一套
```

### 6.5 P3 验收故事

1. 改 goal 的 horizon/success → 预览 → 确认 → 页面刷新后读到新值。
2. 尝试改 area budget → 编译后明确拒绝,没有任何隧道写调用。
3. 写项目记忆 → 必须选已知 project slug → 回执带 memory ref。
4. 新建 team role 的非法 YAML → panel 早失败或私域回滚,前端不得显示成功。

## 7. P4 — Hermes Runs discovery 与实现(已上线兼容基线)

> **ADR 0077 后的定位:**`card_id` / `run_id` / `task_events` 均是 Hermes backend 既有真相。
> P4 只建 `RunProjection`,不创建 Cockpit-owned card/run 状态机。若未来需要跨系统持久 Operation,
> 该对象现已由 one-creator Task Plane 承接;P4 保留为 P7 的 legacy/fallback 基线。

### 7.1 先回答四个事实问题

在写 Run UI 前,对真实 `cockpit_snapshot` / kanban 读面做 discovery:

1. 能否稳定拿到 `card_id / current_run_id / assignee / status / parent dependencies`?
2. 能否拿到最后真实事件时间,而不是卡更新时间猜测?
3. `blocked` 原因能否区分“等人 / 等系统 / 等外部”?
4. 一次从 Cockpit 发起的命令能否持久关联到 card/run?

结果直接回填下表,不另建散落文档。若结论要求改 one-creator,再由那边的独立 brief 承接。
**四问未答清前不写百分比进度。**

| 问题 | 结论 | 证据路径/命令 | 是否阻塞 |
|---|---|---|---|
| card/run/dependency 字段是否齐 | **齐**:tasks.current_run_id + task_links | one-creator `9f0d24e` · `active_runs()` | 否 |
| last event 是否可信可取 | **可取**:task_events 每卡 MAX(id),只出 id/kind/time | `selftest_runs_projection.py` | 否 |
| blocked holder 是否结构化 | **部分齐**:blocked→human;running 按 hand/bridge→external/system | P4A holder 闭集 + P4B 映射测试 | “失速”仍缺权威阈值 |
| command→card/run 能否持久关联 | **不能**:P0–P3 command 只在会话内 | 无源头 correlation 字段 | 阻塞跨刷新 Command thread,不阻塞 Runs 页 |

### 7.2 可在 oc-cockpit 派生的部分

若快照已有足够字段,在 `panel/src/project.ts` 或独立 `panel/src/runs.ts` 确定性投影:

```text
status + assignee + last_event + dependency
  → ball_holder
  → run_state
  → current_node / next_node
```

所有派生口径必须是纯函数 + fixture,不能调用 LLM 判断状态。

### 7.3 跨仓停线条件

出现任一情况,立即停止在 `oc-cockpit` 继续补丁:

- 没有 command→card/run 的持久关联位置。
- 没有可信 last event / dependency / result evidence。
- 需要 panel 自建数据库才能跨刷新保存 Run。
- 需要把 blocked 自由文本靠 LLM 猜成 holder 才能分组。

处理方式:

1. 在 one-creator 新建 brief,定义最小源头字段或读工具。
2. 由 one-creator 分支实现并验收。
3. 本分支只更新 `contract/run.ts` 镜像和消费代码。

### 7.4 Run UI 预计文件

```text
panel/src/runs.ts
contract/run.ts
web/src/components/RunsDomain.tsx
web/src/components/RunRow.tsx
web/src/components/RunDetail.tsx
web/src/components/RunPath.tsx
web/src/components/RunTimeline.tsx
```

### 7.5 P4 验收

- 每个 Run 的状态都能点回至少一个客观证据。
- “等我”项必然进入收件箱或已有对应消息;两处引用同一来源,不复制状态。
- 某节点无输出时显示 unknown/failed,不把缺失当完成。
- 完整 DAG 仅二级展开;默认关键路径不超过前/中/后三层。

### 7.6 P4C 派 / 控(已实现)

- Intent Rail 增加“派任务”。只有**单项目 + 单角色 + 单交付物 + 明确 success**能生成单卡草案。
- 草案经进程 HMAC 绑定,确认后调用既有 `team_commit`;回执只认私域 `staged[].id`。
- 出现 `steps / depends_on / subtasks` 一律拒绝轻量直派;复杂任务返回 `/work plan` 语义引用。
- 控制不做本地卡片编辑器。每条 Run 给 Hermes card 证据引用 + `brain-mcp://kanban` 控制面引用,
  用户去原系统操作或交给手经 MCP 遥控。
- Command 仍不持久化;跨刷新 correlation 留给 one-creator 源头契约,不由 panel 私建表。

### 7.7 P4D Run 详情(已实现)

- 深链:`?v=run&run=<board>:<card_id>`;标识只来自 Hermes authority,URL 不持状态。
- 默认只展示 `depends_on → current → unlocks`,两侧均直接来自 `task_links`。
- 邻居仍在活跃投影时可继续下钻;不在时只给 `kanban://` 语义引用,不编标题/状态。
- 最近事件只显示 Hermes event metadata;完成判据等未出境字段明确显示“源未提供”。
- Run 已结束或深链失效时显示诚实空态,不从 sessionStorage/旧会话补状态。

## 8. P5 — Records 与记忆接缝

### 8.1 第一版 Records

只消费真实可得回执:

- P2 的回答来源回执。
- P3 的声明变更回执。
- P4 的 Run 完成/失败结果。

若这些回执刷新后没有权威可读位置,不得用 localStorage 冒充历史。

### 8.2 one-creator 前置

长期 Records 需要 `runlog` 或等价的权威索引。P5A 已落 metadata-only 权威索引,
因此审计面不再被 runlog 阻塞;完整对话/运行正文归档仍等待 one-creator 的 runlog-export。

要求的最小接口是**索引**,不是正文出境:

```text
receipt id / type / timestamp / actor / target refs / outcome / evidence refs / memory ref
```

正文继续留在项目、看板、report 与 memory 真相源。

### 8.3 记忆门

- Run 完成后可建议“记住什么”,默认只产生候选。
- 用户确认后走现有 project memory 写路径。
- “上浮全局记忆”不在本仓实现,等待 one-creator 记忆分级门。
- UI 必须区分 runlog / project memory / global selected memory。

### 8.4 P5A/P5B/P5C 终态回执已实现边界

- one-creator 权威落点:`hermes-home/memories/records/index.jsonl`,append-only、metadata-only。
- 私域工具:`record_append / record_list`,只在 founder cockpit surface,worker wire 上不可见。
- `receipt_id` 同内容重试幂等;同 ID 异内容拒绝改写历史。
- projection 源失败时省略顶层 `records`;已知为空才输出 `[]`,正文/result/外部 URL 不过白名单。
- panel 在回答、声明应用、Run 落卡成功后补写索引。业务成功但索引失败时返回 `pending`,
  HMAC 绑定精确 record 后才允许 `/api/records/retry`;不伪装回滚业务动作。
- Records 页面 newest-first 展示类型/时间/actor/outcome 与语义引用,不消费 sessionStorage 历史。
- Hermes 原生 `task_runs` 是终态权威:`completed→completed`,`reclaimed→canceled`,
  执行故障→`failed`;`blocked` 不伪装终态。同步由 no-agent housekeeping cron 幂等完成。
- completed Run 才出现 project memory 候选;项目与 `records://` 来源自动钉住,正文保持空。
  用户写结论并确认后复用 `memory_write`;memory 变更回执反链原 Run receipt,不复制 result/summary。

刻意延期到 one-creator 记忆层:

- runlog-export 与 global selected memory 上浮门仍按 one-creator memory brief 待建;Records 不替代它们。

## 9. P6 — 合作伙伴与手机

### 9.1 合作伙伴

前置是服务端 principal/scope 契约,不是 CSS 隐藏:

- read-model 只包含共享项目、Run、消息与回执。
- 命令草案只能引用授权 scope 内对象。
- 团队/基建全局地图默认不出境,除非显式授权投影。
- 收件箱按“需要这个接收者介入”重新编译,不把创始人消息原样转发。

已实现 baseline:

- `OC_PARTNER_USERS` 声明 partner 账号与 project slug 闭集;session 只携带签名身份,
  每请求从当前服务端配置重算 scope,改密码会吊销该 partner 旧 session。
- 实际可见项目 = 账号项目闭集 ∩ `exposure=public`;配置误列 private 项目仍不出境。
- Runs 按 project board、消息按授权 kanban evidence、Records 按 project/board 确定性裁剪。
- partner 投影不含全局 focus、area/goal、team、infra、内部 attention/instances/memory 指针或 repo ref。
- `/api/me` 只返回 principal kind/id,project scope 不回浏览器。
- partner 只可读授权 read-model + snapshot 快答。写端点与 project/team profile 咨询统一 403;
  前端隐藏只是 UX,安全边界在 panel。

刻意未开放:partner 直接修改/派卡。当前确认端点语义是“即时应用”,没有 partner 提交→founder 审批
的权威状态机;在那层存在前,借 founder cockpit 工具代写属于权限放大。

### 9.2 手机

在桌面生命周期 IA 验证后再做:

```text
底栏:收件箱 / 运行 / 地图
全屏 Intent Rail
Run 默认只显示当前节点 + 一个主动作
记录作为运行二级页
```

已实现:

- ≤640px 固定三项底栏:收件箱 / 运行 / 地图;桌面全导航不横向硬塞进手机。
- Records 由运行页“历史记录”进入,底栏保持“运行”选中。
- Intent Rail 展开覆盖完整视口;收起按钮抬到底栏上方。
- TopBar 收成焦点 + 状态,omnibox 退出手机常驻位;390/480px 有布局与视觉门。

## 10. P7 — Task Plane consumer migration

> 私域实施权威与完整 Phase 见 one-creator
> `docs/briefs/task-plane-spec-and-implementation-plan.md`。本节只管 Cockpit 消费侧。

> **实施结果:**one-creator 已发布 Brain-owned + legacy virtual Task snapshot;Panel 严格投影
> Task state/substate/holder/nextAction 并在服务端裁 partner scope;Web 页面名仍为“运行”,
> `tasks` 在场即完全不混排 `runs`,`tasks=null` 才显示明确标记的兼容视图。新深链使用 opaque
> Task ID,旧 `board:card` 不依赖 Runs 数组即可解析到 backend Task。生产部署与观察窗口待执行。

### P7.0 前置(阻塞)

- one-creator `BrainSnapshot.tasks` 契约与 fixture 已发布;
- Task Store/policy 已有 self/peer happy path;
- partner scope 能在私域/Panel 入口用 `projectRef` 判定;
- tasks 源的 null/empty 语义已冻结。

前置未齐时只保留现有 Runs,不得用前端 fixture 冒充 Task Plane 上线。

### P7.1 Dual contract

目标文件:

```text
contract/task.ts                 TaskProjection / TaskSource / TaskStatus / NextAction
contract/snapshot.ts             BrainTaskRecord + tasks?
contract/cockpit.ts              tasks:null|[]|items,保留 runs
panel/src/tasks.ts               私域 A2A Task → 人分辨率纯投影
panel/src/project.ts             仅装配,不再塞 Task 状态逻辑
panel/src/smoke.ts               正负例
```

纪律:

- A2A state 与 OC substate 分字段,不扩 enum;
- `TaskProjection.id` 是 opaque string,Web 不解析;
- backend refs 是 discriminated union;默认不要求 Hermes;
- tasks 与 runs 同时存在时不合并,避免同一 Hermes 工作双份;
- tasks 缺席才 fallback runs;`null` 仍是未知,不是空。

### P7.2 Task-first Panel + partner scope

- founder 获取全部获准 Task metadata;
- partner Task = `projectRef ∈ account.projects ∩ exposure=public`;
- partner 删除 constraints 私域细节、backend native refs、内部 Agent/Infra refs与 Artifact 正文;
- 无权 Task 与不存在统一 not-found;
- `/api/ask` 的 snapshot context 只吃已 scope 的 TaskProjection。

### P7.3 Web migration

```text
RunsDomain.tsx  → 页面名仍“运行”,props 改 TaskProjection
RunDetail.tsx   → 新 TaskDetail;旧组件暂留 legacy fallback
run-key.ts      → taskKey(opaque id);旧 board:card parser 保留
Shell.tsx       → tasks-first 路由
RunDraft/Receipt → TaskDraft/Receipt;兼容旧 wire 至私域切换
```

列表默认显示 title/state/substate/holder/assigned Agent/nextAction。详情显示 objective/success/
constraints/Artifact/Record。只有 Hermes backend 才显示 Card/DAG/Run 二级区。

### P7.4 URL 与回执兼容

```text
新:?v=task&task=<opaque-id>
旧:?v=run&run=<board>:<card_id>
```

- 旧 URL 经 legacy adapter 打开等价 Task detail;
- 新 Records target 用 `task://`;Hermes 证据保留 `kanban://...#run-*`;
- `RunReceipt.card_ids` 在私域新接口稳定前不得先删。

### P7.5 退役门

只有同时满足才停出 `runs`:

1. 核心机连续观察窗口内 tasks 源无降级;
2. Web/Panel/partner E2E 不再请求 runs-only 路径;
3. 旧深链仍由独立 legacy resolver 支持;
4. Records/Memory 已以 task receipt 为系统级结果;
5. 有一键恢复 runs projection 的发布回滚点。

## 11. 测试矩阵

### Type / lint / build

```powershell
cd web
npx tsc -b --force
npx oxlint src
npm run build
```

Panel 与 gateway 按各自 package 的现有 `tsc`/smoke 命令执行;不要从仓库根 `npx` 临时下载错误版本。

### E2E

至少覆盖:

1. 旧 URL → 新等价视图。
2. 收件箱队列动作不回归。
3. 地图四 kind 可深链、可后退。
4. Intent Rail 自动/快照/两类咨询模式。
5. change draft 未确认不发请求。
6. readonly 字段负例真的 400。
7. Task A2A state + OC substate + holder + unknown 负例。
8. 窄屏 drawer/bottom sheet 不遮主动作。
9. tasks missing→runs fallback,tasks present→不重复。
10. partner secret marker 不出 Task JSON/LLM prompt/Artifact refs。

### 视觉基线

保留最少一张:

```text
inbox list / task list / task detail / Hermes backend detail / map object / intent rail expanded / narrow
```

只在结构稳定后更新基线;探索期不要用大量截图锁死尚未定稿的排版。

## 12. 发布与回滚

### 分支期

- 新 IA 只在本 worktree/分支开发,不加长期 feature flag。
- 每个阶段独立 commit,方便只 cherry-pick P1/P2 或整体 revert。
- 不在主 worktree 清理用户的未跟踪文件。

### 合并前

1. P1/P2 先用 fixture 跑完整 e2e 与桌面/窄屏截图。
2. 用真实隧道验证快照直答与两个 profile 咨询。
3. P3 至少跑一个真实 goal 变更和一个 readonly 拒绝。
4. P4/P5 若跨仓依赖未落地,保持明确空态,不得 fixture 冒充生产能力。
5. P7 必须先核心机 Task Plane/Brain MCP,后 Panel,最后 Web;逆序会让前端读到不存在的契约。

### 回滚

- 页面 IA 与 Intent Rail 可通过 revert 对应阶段提交回滚。
- 契约新增保持向后兼容直到旧消费者下线。
- 不做双写迁移,因为 Cockpit 不持业务真相。
- P7 可独立关闭 tasks-first 回到 runs fallback;不得回滚/删除已产生的 Task authority 数据。

## 13. 历史首个实施切片(P0–P2,已完成)

批准设计后,第一刀只做 **P0 + P1 + P2 的薄切片**:

1. 新导航与 Map 包装,保留全部现有域组件。
2. Runs/Records 用诚实空态,不造数据。
3. Intent Rail 增加 mode 与回答 provenance。
4. 不做自然语言写入、不做 Run 编排、不改 gateway。

它能最便宜地验证三个核心假设:

- 生命周期导航是否比五频道平铺更自然。
- 本地快答与私域咨询显式分层是否降低误解。
- 四域退入地图后,用户是否仍能快速找到原始上下文。

三个假设未被真实使用验证前,不进入 P3/P4。

## 14. 下一落地门(P7.5)

1. 核心机先部署 one-creator Task snapshot,确认 `sources.tasks/task_legacy` 与 null/empty 语义;
2. 再部署 Panel,最后 Web,保持一键回到 runs fallback;
3. 连续观察窗口内检查 Task 源、partner scope、旧深链与回执关联;
4. P8 Task receipts/Memory 完成前不停止 `runs` 双出、不删除 RunReceipt 兼容字段。
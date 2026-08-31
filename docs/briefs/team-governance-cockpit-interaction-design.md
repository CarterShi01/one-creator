# Cockpit Team Governance：高频运维工作台交互设计（已被替代）

> **状态：历史方案，未实施。** 本文保留上一轮“单一治理工作台”推演；后一版
> [`team-clean-target-architecture.md`](team-clean-target-architecture.md) 的底层架构已被 Founder 否决。
> 「全景 / 建设 / 审核 / 运行」上层交互仍可继续讨论，但不代表其 Blueprint 底层成立。
>
> 本文曾基于当前 Cockpit 已完成的 Team「能力全景 / 治理」两页收口，
> 本文定义未来 Case 后端具备后，治理页如何升级。它不授权本轮修改前端或后台。
>
> 后端领域合同见
> [`team-governance-extensible-domain-design.md`](team-governance-extensible-domain-design.md)。

## 0. 产品定位

Team「能力全景」回答：**现在的团队是什么、谁拥有什么能力、关系怎样。**

Team「治理」回答：**哪些 Team 事项需要我判断、为什么、准备改什么、证据够不够、应用后怎样。**

治理页不是报告墙、监控大盘、Draft 列表或另一个 GitHub。它是 Team Ops 的高频 human-in-the-loop
工作台，围绕一个单位组织所有信息：`TeamChangeCase`。

它必须让 Founder 在三种时间预算下都有明确收益：

- **30 秒**：知道是否有必须处理的高风险事项；
- **3 分钟**：完成一个低/中风险 Case 的判断；
- **15 分钟**：看懂复杂 Skill/MCP 引入的结构变化、评测和回滚计划。

## 1. 设计研究与可借模式

### 1.1 GitHub Pull Request：一个变更上下文，四种阅读角度

[GitHub Pull Request](https://docs.github.com/en/pull-requests/get-started/about-pull-requests) 把 Conversation、
Commits、Checks、Files changed 和 merge readiness 放在同一个变更对象下；review 可以 approve、comment、
request changes，代码更新后旧 approval 可失效。

OC 采纳：

- Case 内部同时看“为什么、变更、Checks、时间线”；
- Decision 必须绑定精确 ProposalRevision；
- Proposal 更新后旧批准显示为 stale，而不是静默沿用；
- required gates 和人工 Decision 共同决定能否进入 PR/apply。

OC 不照搬：

- 不把 Cockpit 变成完整代码评论器；文件行级讨论仍可 deep-link 到真实 PR；
- Governance 的第一层是业务语义和 Contexture graph delta，文件 diff 是第二层证据。

### 1.2 GitHub Security Alerts：治理需要理由、关闭和重开

[GitHub Code Scanning](https://docs.github.com/en/code-security/how-tos/manage-security-alerts/manage-code-scanning-alerts/resolve-alerts)
要求先查看 alert，再选择 dismissal reason，可补充 comment、保留时间线并 reopen；批量 dismiss 建立在过滤后的
同类事项上。

OC 采纳：

- `dismiss`、`accept_risk`、`request_revision` 都必须选理由并可补充说明；
- 被关闭的 health/risk Case 可以 reopen；
- 只有相同 finding kind、相同理由的 triage 可批量处理；
- 永不提供 bulk approve、bulk retire、bulk apply。

### 1.3 Backstage：Catalog 是导航心智模型，不是真相源

[Backstage Catalog Graph](https://backstage.io/docs/features/software-catalog/creating-the-catalog-graph/) 强调图谱应表达
人的心智模型和关系，用 GitOps/PR 修改权威声明；实时信息通过节点插件附着，而不是塞进 Catalog 成为第二权威。
[Tech Insights](https://github.com/backstage/community-plugins/tree/main/workspaces/tech-insights) 则用按实体类型配置的
scorecard/check，以及 only-failed/dense 视图帮助治理。

OC 采纳：

- 能力全景继续是 Team 的主要空间索引；
- Case 展示 proposed graph overlay，但不能从图上直接改声明；
- gates 按 Case purpose 和 artifact kind 组合；
- 默认 failed-first，完整 scorecard 按需展开。

OC 不照搬：不建立通用插件门户或第二份 Catalog；Contexture Index 和 Team Module 已经是 OC 的语义中心。

### 1.4 MLflow Registry：比较版本，而不是讨论抽象“好不好”

[MLflow Model Registry](https://mlflow.org/docs/latest/ml/model-registry/workflow) 通过具体 version、tags、aliases、
环境和 champion/challenger 组织评测与晋级；其 MCP Registry 也支持
[版本比较和 Draft/Active/Deprecated 生命周期](https://www.mlflow.org/docs/latest/genai/mcp-registry/manage-versions-and-aliases/)。

OC 采纳：

- current 与 candidate 总是成对展示；
- baseline、candidate、delta、环境分开；
- Proposal revision 和 artifact digest 显式可见；
- 晋级是环境与版本的治理动作，不用模糊的全局“已发布”状态。

### 1.5 Argo Rollouts：应用不是终点

[Argo Rollouts](https://github.com/argoproj/argo-rollouts/blob/master/docs/getting-started.md) 把 rollout 拆成 canary、
暂停观察、manual promote、abort 和 stable fallback。

OC 采纳：

- `approved → applied → observing → verified` 必须分开；
- 应用与观察阶段显示 stable/current 和 candidate；
- 高风险变更提供 promote/abort/rollback，而不是一个“完成”按钮；
- gate failed 或指标恶化时把下一动作放到队列顶部。

## 2. 信息架构：仍然只有两个 Team 顶层 Tab

```text
Team
├── 能力全景
│   └── Current Contexture：Team → Role → Skill / Tool
└── 治理
    ├── 待我处理            默认
    ├── 生产与评测中
    ├── 应用与观察中
    └── 全部记录
```

四项不是新的顶层 Tab，而是同一个治理工作台的保存过滤器。URL 保持可分享：

```text
?v=team&lens=review
  &queue=needs_me
  &case=tcase_...
  &section=change
  &purpose=skill.evolution
  &risk=high
```

浏览器 Back/Forward 必须恢复 queue、filters、Case 和 detail section。

## 3. 桌面布局

```text
┌──────────────────────────────────────────────────────────────────────────────┐
│ Team / 治理      [搜索 Case/Role/Skill]  [+ 新建治理事项]                   │
│ [待我处理 4] [生产与评测 3] [应用与观察 2] [全部]   风险 ▾ 类型 ▾ 来源 ▾  │
├──────────────────────┬───────────────────────────────────────────────────────┤
│ CASE QUEUE           │ CASE DETAIL                                           │
│                      │                                                       │
│ ● 高 · Gate failed  │ 改进 software-development Skill          tcase_...    │
│ Skill evolution      │ [revision 3] [中风险] [等待你批准]                    │
│ software-development │                                                       │
│ 2h · 3/4 gates       │ 这次为什么做 / 一句话变更 / 阻塞项                    │
│                      │                                                       │
│ ○ 中 · Reviewable   │ [概览] [变更 12] [证据与 Checks 4] [应用与时间线]    │
│ MCP acquisition      │ ───────────────────────────────────────────────────   │
│ sales-method         │                                                       │
│ 1d · +Tool +Skill    │ Current graph   →   Proposed graph                    │
│                      │ semantic delta / impact / file diff                   │
│ ...                  │                                                       │
│                      ├───────────────────────────────────────────────────────┤
│                      │ [要求修改] [驳回 ▾]                 [批准进入 PR]     │
└──────────────────────┴───────────────────────────────────────────────────────┘
```

### 3.1 为什么采用双栏，不采用 Dashboard 卡片墙

- 主要动作是连续处理多个 Case，固定队列能减少返回成本；
- Detail 需要容纳 graph delta、diff 和评测，抽屉过窄；
- 统计卡不能替代下一动作；总数只放在 queue badge，不占据首屏；
- 当前 Cockpit 已有有界画布和 sticky detail 的视觉语言，可以复用而不另起一套 shell。

建议宽度：队列 300–340px，详情 `minmax(0, 1fr)`；低于约 980px 进入单列导航。

## 4. Queue：先呈现“下一动作”，不是对象字段

### 4.1 默认排序

按以下稳定规则排序，不使用不可解释的 AI 综合分：

1. 需要人工阻断决定；
2. 安全/credential/写 Tool 高风险；
3. gate failed、rollout regression、stale approval；
4. 截止时间或 Decision expiry；
5. 风险、影响面、等待时长；
6. 其余按更新时间。

每个 Case row 只显示六项：

- 当前 next action；
- risk/severity；
- purpose；
- 主要 subject；
- 一句 why/change summary；
- freshness + gate progress。

不在列表堆 producer model、完整 refs、十个指标或正文摘要。

### 4.2 四个派生队列

| Queue | 进入条件 | 人的主要动作 |
|---|---|---|
| 待我处理 | reviewable、gate failed、revision requested、urgent finding、stale decision | 决策、补证据、指派 revision |
| 生产与评测中 | exploring、authoring、proposed、assessing | 观察进度、取消、调整预算/范围 |
| 应用与观察中 | approved、PR、applying、canary、observing、rollback | promote、abort、确认验证 |
| 全部记录 | closed、dismissed、verified、accepted risk | 审计、reopen、复用历史 |

### 4.3 筛选

首批过滤：

```text
purpose        Skill 生产 / Skill 进化 / 外部引入 / 组织调整 / 生命周期
subject kind   Role / Skill / Tool / MCP / binding
risk           high / medium / low
next action    founder / producer / evaluator / distribution / none
gate           failed / unavailable / pending / passed
source         learn / session / usage / registry / security / manual
age            today / 7d / 30d / stale
```

过滤器必须进入 URL；常用组合可以保存，但不需要第一版就做复杂 query builder。

## 5. Case Detail：六问结构

### 5.1 Header 与 readiness box

Header 永远显示：

- title、Case ID、purpose、risk；
- subject exact refs；
- current Proposal revision 与 base digest；
- producer/provenance；
- derived stage 和下一动作。

其下是一个 readiness box：

```text
可批准进入 PR
3 个 required gates 已通过；1 个建议 gate unavailable，不阻断。
影响 2 个 Role、0 个 Project；已有 rollback plan。
```

或：

```text
暂不可批准
held-out regression 未通过：当前 84%，候选 77%。
[查看失败样本] [要求生成 revision]
```

它必须解释为什么 ready/blocked，不能只显示红绿灯。

### 5.2 概览：为什么与准备做什么

默认 section，适合 30 秒到 3 分钟决策：

- Brief：problem、desired outcome、constraints、acceptance；
- Evidence summary：支持证据和反证据分开；
- Proposal hypothesis；
- 一句话 semantic change；
- expected effect 与 rollback summary；
- alternatives：reuse/adapt/build/wrap/不做，为什么选当前方案。

### 5.3 变更：先语义图，再文件 diff

变更 section 分三层渐进披露：

1. **ChangeSet summary**：`+1 Tool · +1 Skill · +2 bindings · retire 1 Skill`；
2. **Contexture before/after**：只渲染受影响子图，current 实线、proposed 高亮虚线、remove 淡红；
3. **Artifact/file diff**：`SKILL.md/scripts/references/assets`，按需加载，可跳到真实 PR。

每个 Delta 展示：op、target、before/after、依赖、风险、是否可独立 rollback。多 Delta 原子组必须明确标记
“全部应用或全部回滚”。

### 5.4 证据与 Checks：required-first、failed-first

不要用单个“健康分 82”。按 gate 分组：

```text
Required
✓ Contexture compile
✓ Agent Skills structure
✕ Held-out regression          77% vs current 84%
… Security static              running

Recommended
— License review               unavailable：上游未声明 SPDX
✓ Routing confusion            -18%
```

每个 gate 可展开查看：evaluator/version、输入 digest、baseline/candidate、样本量、阈值、失败样本、运行成本、
时间和日志引用。`failed / unavailable / skipped / pending` 必须有不同语义，不能都显示灰色。

### 5.5 影响：人和系统的 blast radius

按 Contexture 反向依赖生成：

- 受影响 Role；
- 受影响 Skill/Tool/binding；
- 相关 Project/Automation；
- 当前激活/使用；
- credential 与写 Tool；
- breaking ref、route、schema；
- 替代品与迁移顺序。

点击关系可回到能力全景的精确节点；不复制一套资源详情。

### 5.6 应用与时间线

一个不可变 timeline 串联：

```text
Brief created
Evidence attached
Proposal r1 generated
Gate failed
Proposal r2 superseded r1
Decision approved r2
PR opened / merged
Contexture compiled
Canary observing
Verified / Rolled back
```

每条事件显示 actor/provider、time、artifact/digest 和 receipt。应用阶段顶部额外显示 current stable、candidate、
观察窗口、核心指标、promote/abort 条件。

## 6. 决策交互

### 6.1 按钮必须说出真实后果

错误文案：`批准`、`应用`、`完成`。

目标文案：

```text
批准进入 PR
要求生成新 Revision
驳回此 Proposal
接受风险并关闭 Finding
Promote Candidate
Abort 并恢复 Stable
```

Decision bar sticky 在 detail 底部；只有用户滚动到 readiness/变更摘要，或显式确认已经审阅，才启用高风险批准。

### 6.2 确认层级

| 动作 | 交互 |
|---|---|
| 低风险 request revision / dismiss | reason popover，不跳页 |
| 中风险批准进入 PR | summary confirmation，列出 scope 和未通过的非阻断 gate |
| 高风险 bind 写 Tool、disable、retire、promote | modal，要求选择 rollout/rollback、授权范围和 expiry |
| accept risk | 必选 reason、expiry/review date，可 reopen |
| rollback | 显示恢复到哪个 digest、哪些 Receipt 将产生 |

任何动作失败都保留表单和 Case 位置，并明确“Decision 未写入”；禁止 optimistic 假成功。

### 6.3 批量动作边界

允许：同类低风险 finding 的 assign、label、dismiss/accept-risk，且必须同一个 reason。

禁止：bulk approve、bulk apply、bulk disable、bulk retire、bulk rollback。

## 7. 主动创建与全景联动

### 7.1 `+ 新建治理事项`

菜单按用户目标命名，不按 Delta 命名：

```text
从当前 Session 抽象 Skill
生产一个新 Skill
搜索外部 Role/Skill/MCP 方案
改进已有 Role/Skill
为 Role 配备能力
调整 Team 结构
评估停用或退休
提交安全/质量问题
```

第一步只创建 Brief：问题、期望结果、对象、约束、验收。系统随后建议 workflow 和 required gates；
不要求用户先知道 `declare/relate/transition`。

### 7.2 从能力全景发起

Role 节点：`改进职责 / 配备能力 / 拆分或合并 / 搜索替代 Role`。

Skill 节点：`从 Session 改进 / 生产 Revision / 查看评测 / 合并重复 / 停用退休`。

Tool 节点：`检查权限与安全 / 调整 binding / 包装或替换 MCP / 停用`。

点击只预填 exact ref、current digest 和 purpose，进入 Brief editor。图上没有“一键删除/应用”。

### 7.3 从 `/learn` 进入

`/learn` 完成 Team 路线后应返回 Case deep-link。Cockpit 打开时先显示 Brief 和 Session Evidence 的授权范围，
用户可以：

- 直接补写 Proposal；
- 选择 author/evolver Provider；
- 只保存 Brief，稍后处理；
- 判定应写 Memory 而不是 Team，关闭 Case 并保留理由。

## 8. 状态、空态和异常态

### 8.1 三种“没有内容”不能混

- `0 个待处理`：平静空态，“当前没有需要你的 Team 决策”；
- Provider unavailable：警告，“Session Evidence 暂不可读”，不能说没有问题；
- 数据 stale：显示最后更新和受影响队列，仍允许读历史但禁止高风险 Decision。

### 8.2 通知只针对下一动作

发送通知的事件：

- 新高风险 Case 需要 Founder；
- required gate failed；
- Proposal 更新使旧 Decision stale；
- rollout 等待 promote/abort；
- post-apply regression 或 rollback 完成。

不通知：每日扫描完成、无建议周报、普通 Evidence 新增、纯计数变化。

## 9. 移动端与可访问性

### 9.1 移动端

低于约 980px：

```text
Queue list → Case detail 独立路由 → Section accordion/tab → sticky bottom actions
```

- 不在手机同时显示队列与详情；Back 精确回到原筛选和滚动位置；
- graph delta 改为受影响节点/边列表，提供“在能力全景打开”；
- diff 默认 summary，只在用户展开时加载；
- decision 按钮触控目标不少于 44px；modal 不超过一屏且可滚动。

### 9.2 可访问性

- Queue 是语义列表，Case 当前项有 `aria-current`；
- gates 不只靠颜色，带图标和文字状态；
- graph delta 始终有等价表格；
- Decision result 通过 live region 宣告；
- focus 在打开 Case、切 section、Decision 完成后有确定去向；
- 时间、风险、状态不使用只有缩写的 tooltip。

## 10. 数据加载与 API projection

高频页面不能一次搬进 Session 正文、全图和全部 diff。

```text
GET /team/governance/cases
  → bounded CaseSummary[]：queue、next_action、risk、subject、gate summary、freshness

GET /team/governance/cases/{id}
  → Brief、Proposal header、readiness、impact summary、timeline summary

GET /team/governance/cases/{id}/change
  → ChangeSet、affected subgraph、artifact diff refs

GET /team/governance/cases/{id}/assessments
  → gates + lazy failure samples/log refs

GET /team/governance/cases/{id}/timeline
  → paginated events/Decision/Receipt
```

写口仍是独立 use case，不把整个 Case PUT 回去：

```text
create_brief
request_proposal
attach_evidence_ref
request_assessment
decide_proposal
request_apply
promote_rollout
abort_rollout
reopen_case
```

所有写动作支持 idempotency key、expected revision 和明确 receipt。

## 11. 第一版范围

Case 后端落地后的第一版只做：

1. 四个派生队列和 URL 状态；
2. Case overview/readiness；
3. semantic ChangeSet + 受影响 Contexture 子图；
4. required gates；
5. approve/request revision/dismiss/accept risk；
6. Decision/PR/apply/verify timeline；
7. 从全景节点和 `/learn` deep-link 进入 Case。

暂缓：

- 行级 diff 评论器；
- 自定义 Dashboard；
- 自定义 gate builder；
- 复杂批量操作；
- 在 Cockpit 内编辑完整 Skill package；
- 自动 promote/retire；
- 把第三方 evaluator UI iframe 进来。

## 12. 验收标准

- 用户能在 30 秒内识别最高风险、真正需要他的 Team Case；
- 列表不打开详情也能知道 next action；
- 一个低风险 reviewable Case 可在 3 分钟内完成决定；
- Decision 前能看到 why、semantic delta、required gates、impact 和 rollback；
- Proposal 更新后旧 Decision 明确 stale；
- approved、applied、verified 在 UI 中绝不混用；
- failed/unavailable/stale/empty 清楚区分；
- 手机可完成 review、request revision 和 dismiss；
- 任一 graph 信息有键盘/读屏等价物；
- Cockpit 只消费 Team Case projection，不成为新的治理真相源。

## 13. 最终页面原则

治理页不是让用户“看 Team 数据”，而是让用户稳定完成一个决策循环：

```text
看到下一动作
→ 理解为什么
→ 比较 current / candidate
→ 检查证据和影响
→ 做出有范围、有理由的 Decision
→ 跟踪应用和验证
```

全景提供空间理解，治理提供时间与决策闭环。二者共享 exact Contexture ref 和 Case deep-link，
共同构成 Team 的完整人类视图。

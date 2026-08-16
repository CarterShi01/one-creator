---
doc: topic-brief
title: "OC 交互使用与成本优化——用户视角、命令流程与渐进式披露"
status: proposed
owner: architect
summary: "从用户只感知 curl oc、oc 命令和当前 Hand session 出发，统一研究交互流程、命令心智、Agent Profile 激活、MCP Tool View、上下文成本与 E2E 费用；以外向内推导替代从内部模块拼 UI。"
design_refs: ["command-surface", "hand-oc-contact-surface", "disclosure-plane", "agent-interface-compilation", "context-interface", "top-level-module-architecture"]
last_reconciled: "2026-08-16"
---

# OC 交互使用与成本优化

> 这是下一轮独立 session 的**主题启动文档**，不是已经批准的终态设计，也不授权立即大改协议。
>
> 新 session 应先从用户流程和真实成本建立基线，再向内推导 Agent Profile、Brain MCP、Distribution、
> Domain、Team 与 Runner 的改动。不要从“怎样把 125 个 tools 分组”开始，那会再次由内部结构反推用户界面。
>
> **2026-08-16 证据修订与实施状态：**迁移后审计见
> [`../research/post-migration-progressive-disclosure-audit.md`](../research/post-migration-progressive-disclosure-audit.md)。
> 它否定了“125 份 schema 在 Claude Code 每轮常驻”和“约 ¥5.72 是可追溯当前成本基线”两个前提，并
> 修订 ADR 0117：逻辑披露属于既有 `InstallationPlan`，不新增 Brain `ToolView` owner 或平行
> `DisclosurePlan`。本轮已完成上游 refs、语义 plan/render 分离和三端静态/安装期适配；同会话动态刷新、
> provider-aware receipt 与付费 golden journeys 仍未完成。

## 0. 先给结论

上一轮完成了 OC Agent 接口编译架构：

```text
Domain / Team truth
  → Brain MCP machine surface + Agent Profile identity surface
  → Distribution resolve/render/package/apply
  → Claude Code / Codex / Hermes
```

这一轮要解决的是它的下一层问题：**编译后的 Agent 接口边界已清楚，但迁移时没有把 Profile/Entrypoint
requirements 穿透成可审计的逻辑披露 view。** Full Registry 的 125 个工具是兼容/审计规模，不等于每轮
context 税：Claude Code 与 Hermes 已有 schema defer/Tool Search，Codex 有原生 allowlist。真实回归是
短描述、入口依赖、connector operation 和 lifecycle policy 没有完整穿过 resolve → plan → adapter。

因此，本主题的目标不是简单“省 token”，而是同时优化四件互相约束的事：

1. 用户如何表达意图，是否知道下一步该说什么；
2. 命令、自然语言、Profile 和 Domain 前门怎样分工；
3. 每个 session 在每个阶段应该知道多少，而不是一次看见全部能力；
4. 如何把交互质量、延迟、token 和人民币成本变成可观测、可设预算的工程指标。

一句话目标：

> 用户仍然只需要 `curl oc`、`oc` 和自己熟悉的 Agent；OC 内部按意图渐进披露最小充分上下文，
> 完整能力仍在 Brain 单一权威中，权限仍由服务端执行。

## 1. 为什么单独开这个 topic

### 1.1 它不是上一轮架构迁移的补丁

上一轮回答了“什么是真相、什么是说明、什么是线协议、什么是分发物”：

| 问题 | 当前 owner |
|---|---|
| Domain 能做什么 | `domain/` + concrete Domain |
| Brain 实际注册什么 | `brain-mcp/` SurfaceRegistry |
| Agent 以什么身份理解和工作 | `agent-profile/` |
| 某个 Hand 最终安装什么 | `distribution/` |
| Team 业务经验是什么、适合哪只 Hand | `team/` |

本主题回答另一组问题：

| 问题 | 当前缺口 |
|---|---|
| 用户为什么需要知道某个命令 | 缺少统一的用户工作模型与交互预算 |
| 一个 cold session 首先应该知道什么 | 逻辑 base/entrypoint view 已编译；真实 loaded schema receipt 尚缺 |
| 选中 Profile 后应新增看到什么 | Profile logical view 已编译；三端同会话 refresh 尚未证实 |
| 进入某张 Card 后工具面怎样再收窄 | Card tool policy 主要限制本机执行工具，未统一 MCP 披露 |
| 成本超预算时谁阻止继续跑 | 尚无统一 request/token/cost gate |
| E2E 应该验证用户价值还是反复烧完整 Agent | 测试层级与费用层级尚未真正分离 |

所以它应该作为“交互使用及成本优化”主题整体研究，不能零散地在 E2E、Brain 或某个 Hand adapter
里各打一块补丁。

### 1.2 交互、披露与成本是同一个因果链

```text
用户表达不清
  → Agent 需要更多路由/追问轮次
  → 每轮携带过宽工具面和历史
  → 上下文、延迟与费用同步放大
  → 用户更难理解系统是否在推进
  → 再增加命令、说明和补救轮次
```

只压 token 而不理命令流程，容易得到便宜但难用的系统；只改命令文案而不改 session 披露，费用不会降；
只隐藏工具而不保留服务端授权，会把性能优化误做成安全边界。

## 2. 当前基线：先承认真实发生了什么

### 2.1 Brain 与 Hand 的实际披露

迁移后审计得到的基线：

- Brain MCP：125 tools、22 resource templates；
- Claude Code 一次真实 Mode B session：160 个可用 tools，其中 Brain MCP 125 个；
- 同一 session 初始化了 15 个 MCP servers，除 Brain 外还包括 Context7、GitHub、Chrome、a11y、
  Playwright、Serena、shadcn 等；
- 仅 Brain 125 个 tool descriptors：99,078 characters / 105,616 UTF-8 bytes；
- Claude Code `/context` 对 172 个 MCP tools 报告 0 常驻 token；其 MCP Tool Search 延迟具体 schema；
- Hermes 也会把非核心 tools 折叠到 Tool Search，实测出现 71–77 个 deferred tools；
- Codex `enabled_tools` 探针会真实收窄 `/mcp` 可见工具，但官方没有承诺 Skill 选中后的同会话动态刷新。

这些数字可以从以下真相复核：

- Brain 数量：[inventory.json](../../brain-mcp/app/semantic/dist/inventory.json)
- MCP wire fixture：[mcp-wire-baseline.v1.json](../../brain-mcp/tests/fixtures/mcp-wire-baseline.v1.json)
- 统一逻辑 view 与 target conformance：
  [planner.py](../../distribution/plan/planner.py)
- 目标配置、短入口与 lifecycle adapter：
  [renderer.py](../../distribution/render/renderer.py)
- 跨端 exact logical golden：
  [selftest_v2.py](../../distribution/tests/selftest_v2.py)

### 2.2 当前费用样本

原 topic 引用的 `e2e/report/mode-b/final-green-2-20260816` 当前不存在，无法复核 provider、adapter、
accounting 或逐 case receipt。下面的数字只保留为**未证实历史估算**，不得再作为 before 基线：

| 项目 | tokens |
|---|---:|
| 普通输入 | 3,963,713 |
| 缓存读取输入 | 5,885,888 |
| 输出 | 70,974 |
| 原始合计 | 9,920,575 |

当时按腾讯 TokenHub `hy3` 价格
（普通输入 1 元/百万、缓存 0.25 元/百万、输出 4 元/百万）估算，这一轮约 5.72 元；若套餐按原始
token 扣额度，则一轮约消耗 992 万额度。此前同日 `final-green-1` 又消耗约 941 万原始 tokens。

可复核的 2026-08-12 M1–M9 receipt 已在迁移后审计 §7 单独重算；在 provider + accounting provenance
补齐前只报告 token/turn，不报告人民币成本。

官方计费参考：<https://cloud.tencent.com/document/product/1823/130055>

### 2.3 当前观测还不完整

目前 Claude Code 最终 `result` event 能给出聚合 usage，但中间 assistant event 的 usage 常为 0；
Hermes/OpenAI-compatible 路径没有统一把上游 usage 写进 Runner/E2E receipt；路由访问日志能数请求，不能
可靠还原每个 suite 的 token。

因此，Full Registry bytes、客户端实际 loaded schema、provider token 与现金/订阅额度必须分账。下一步
仍是补 provider-aware Interaction Receipt，不能拿 wire fixture 大小或缺 provenance 的聚合数冒充成本。

## 3. 从用户侧开始，而不是从 125 个 tools 开始

### 3.1 用户可感知的产品边界

用户应该只感知三类东西：

```text
安装/接入：curl oc → oc join / sync / doctor
交互：在 CC / Codex / Hermes / future Hand 中自然说话或使用少量稳定命令
结果：看到计划、进度、待决项、产物和可解释的失败
```

用户不应被要求理解：

- Brain MCP 与 Agent Profile 的编译关系；
- Domain Manager、SurfaceRegistry、McpClientManifest；
- System Profile 与 Business Profile 的来源差异；
- 某个能力是 tool、resource、template、skill、hook 还是 plugin；
- 为什么某个 Hand 的原生配置格式不同。

这些内部分类可以决定编译和治理，但不能直接变成用户操作树。

### 3.2 先枚举用户任务，不先枚举命令

P4 先用真实用户语言建立固定任务表：

| 用户任务 | 用户真正想得到的结果 | 当前可能入口 |
|---|---|---|
| 第一次接入 OC | 能在现有 Agent 中开始工作 | `curl oc`、`oc join`、`oc doctor` |
| 推敲一个还没确定的想法 | 看清前提、冲突和选择 | `/ask`、自然语言 |
| 让 OC 推进一件事 | 形成可确认计划并真正启动 | `/do` |
| 看懂做完了什么 | 按最初关注点解释结果 | `/result` |
| 知道现在需要我处理什么 | 一份压缩后的注意力队列 | `/next` |
| 问 OC 自己或系统状态 | 得到解释或诊断 | `/brain`、`oc doctor` |
| 管某个明确领域 | 进入显式 Domain 前门 | `/project`、`/ocgoal`、`/work`、`/team` |
| 增加或沉淀业务经验 | 经验进入 Team 治理链 | `/learn`、Team draft |

这张表只描述现状候选，不预设所有命令都应保留。要逐条回答：

1. 用户是否真的有这个独立任务；
2. 自然语言是否已足够，命令是否提供了可重复、可预期的语义；
3. 它需要几次用户决定和输入；
4. 从触发到首次有用反馈需要几个模型回合；
5. 它需要哪些最小上下文和工具；
6. CC、Codex、Hermes 是否能保持同一心智，而不是只做同名文件。

### 3.3 两种预算必须一起量

已有命令面提出“操作预算”：完成一件事需要多少次人的决定和输入。本主题再增加“机器预算”：

```text
用户预算 = 决定次数 + 输入次数 + 等待/切换次数
机器预算 = 模型请求数 + 普通输入 + 缓存输入 + 输出 + 工具延迟 + 费用
```

一个流程只有同时满足两种预算才算优化。把一次用户输入变成 20 个昂贵 Agent turns，不是好交互；为了省
token 让用户手填十个内部字段，也不是好优化。

## 4. 渐进式披露的时间模型

### 4.1 七个阶段

不要把“session 里有哪些工具”看成一个静态集合。至少区分七个阶段：

| 阶段 | 已知信息 | 应披露内容 | 不应常驻的内容 |
|---|---|---|---|
| P0 安装 | target Hand、机器 | `oc`、安装状态、最小 Brain connector | 全部业务 Profile 正文、全部 tool schema |
| P1 cold session | principal、Hand、cwd | OC 存在、少量入口、项目锚状态 | 所有 Domain 管理工具、所有 leaf MCP |
| P2 意图形成 | 用户一句话/命令 | 相关入口说明、候选 Profile 的短描述 | 不相关 Profile/Skill 正文 |
| P3 Profile 激活 | selected profile(s) | 身份说明、必要 Skill、Profile Tool View | 其他 Profile 的工具与服务 |
| P4 Task/Card 绑定 | project、WorkItem、Card、risk | ContextPack、Card tool policy、窄资源 | 跨项目/跨 Card 的执行能力 |
| P5 按需扩展 | 当前步骤出现能力缺口 | 经治理发现并激活一个 tool/resource/skill group | 全目录一次展开 |
| P6 收尾 | 结果、ledger、待决项 | `/result`、`/next` 所需摘要 | 执行期大结果和无关历史 |

这七阶段不是七个用户动作。大部分应由 OC 自动完成，并在必要时用一句可解释回执告诉用户发生了什么。

### 4.2 目标交互链

```text
用户一句话 / 稳定命令
        │
        ▼
Intent（用户任务，不是内部模块名）
        │
        ├── 选择/确认 Profile
        ├── 绑定 principal + project
        └── 可选绑定 WorkItem/Card
        │
        ▼
Session Tool View（最小可见面）
        │
        ├── 按需读 Resource/Skill 正文
        └── 明确缺口时扩展一个能力组
        │
        ▼
服务端 authorization / scope / approval / audit
        │
        ▼
执行 → 结果压缩 → 下一步
```

## 5. 必须分开的五个概念

| 概念 | 问题 | 建议 owner | 安全含义 |
|---|---|---|---|
| Installation | 机器上安装了什么 | Distribution | 无授权含义 |
| Activation | 本 session/profile 启用了什么 | Hand adapter + runtime session | 无最终授权含义 |
| Disclosure | 模型当前看见什么 | Agent Profile + Brain view projection | 只优化理解/成本 |
| Authorization | principal 是否可调用/读取 | Brain + Domain/Storage policy | 真正安全边界 |
| Execution policy | 这张 Card 可用 shell/network/filesystem 到什么程度 | WorkItem/Card + Runner | 任务级强制边界 |

核心不变量：

> 未披露不等于禁止；已经披露也不等于授权。隐藏工具不能替代服务端 auth，服务端 auth 也不能成为把全部
> schema 常驻模型上下文的理由。

## 6. 当前架构为什么没有自然收窄

### 6.1 Agent Profile 与 Entrypoint requirements 已进入逻辑 view

System Profile 的 Domain operation refs、Business Profile 的 connector operation refs，以及 10 个
Entrypoint 的 Profile/Operation/Resource requirements 已统一 resolve 到稳定逻辑身份。悬空 ref、wire binding
漂移和 connector allow 不对等都会在发布前 fail closed。

### 6.2 Plan 与 Render 已恢复边界

`InstallationPlan` 只含 profiles、entrypoints、logical views、operation filters、lifecycle、conformance、
health/rollback，不再携带目标文件 bytes；`RenderedTree` 才拥有 path/body/mode。三端 entrypoint logical view
逐项相等；Codex/Hermes 的初始 Brain 面编译为入口依赖 allowlist，Hermes 的 10 个入口只安装一份并由各
Profile 通过原生 `skills.external_dirs` 共享。

### 6.3 剩余缺口是运行期精确刷新与收据

三个 target descriptor 目前都把 `session_refresh` 明确标为 `unsupported`：安装期/冷启动投影已收窄，
但选中 Profile/Entrypoint 后能否在同一宿主 session 中精确切换 tool view 尚无共同原语。Claude Code 的
PreToolUse 与 Brain auth/scope/approval 继续只守执行边界，不能被误记为披露实现。

## 7. 终态：Full Registry 与 InstallationPlan logical view

### 7.1 保留完整权威，增加可见投影

```text
Brain McpClientManifest + AgentProfileRelease + EntrypointSpec
        │
        └── Distribution resolve / plan
              ├── target-neutral logical views
              ├── target conformance + degradation
              └── target renderer/runtime adapter
                    → session-visible tools/resources/content
```

建议先用下面两条公式统一讨论：

```text
Disclosed = Base
          ∪ ProfileNeeds
          ∪ IntentNeeds
          ∪ ExplicitOnDemandExtensions

Executable = Disclosed
           ∩ PrincipalGrant
           ∩ ProjectScope
           ∩ CardPolicy
           ∩ HandPolicy
```

第一条是交互与成本编译；第二条是权限与执行约束。它们可以使用相同的稳定 operation identity，但不能合成
一个“看不见就算安全”的集合。

### 7.2 初始 Tool View 可以按用户任务分层

以下只是待实测的起始分类，不是最终工具组：

| View | 用途 | 示例内容 |
|---|---|---|
| `oc.base` | cold session 与路由 | 项目身份、Profile/入口发现、健康摘要 |
| `oc.ask` | 推敲意图 | 只读目标/项目/活摘要 |
| `oc.do` | 提事、确认、启动 | WorkItem intake、计划/提交所需操作 |
| `oc.worker` | 执行一张 Card | `work_next/context/alive/report/signal` |
| `oc.next` | 人的注意力队列 | pending/changes/draft/acceptance 摘要与回应 |
| `oc.result` | 结果解释 | WorkItem/Card/ledger/artifact 只读面 |
| `domain.<name>.reader` | Domain 查询 | 对应 Domain resources |
| `domain.<name>.manager` | System Profile 管理 | 对应 Domain mutations + resources |

一个真实 session 应只拿这些组的并集，而不是因为安装了 OC 就拿完整 Registry。

### 7.3 仍需调研的运行期落点

安装期选择已经确定为 client/adapter 侧编译；仅对同会话精确刷新继续做最小原型比较：

| 方案 | 形状 | 优点 | 风险/待证实 |
|---|---|---|---|
| A. Brain 动态 `tools/list` | 同一端点按 scoped session/credential 返回不同 view | 保留单端点与单一 wire owner | MCP client 如何传稳定 profile/session 身份；list change 支持差异 |
| B. 逻辑 MCP views | 同一 Brain 服务暴露少量逻辑 server/view | 客户端兼容性直观 | 容易重新长成多个端点/重复 API；切换与安装复杂 |
| C. adapter/client 侧过滤 | Distribution 生成 Hand 原生 allowlist | **已用于 cold/base view** | 同会话切换能力不一致 |
| D. 小 base + 按需连接 | cold session 只连 base，需要时加载 view | 成本最低、渐进感最强 | session 热加载能力与 UX 需要逐 Hand 验证 |

选择标准按顺序是：用户无感、协议正确、单一权威、服务端可审计、三 Hand 可实现、token 实测下降、失败可回滚。

### 7.4 “一个 Brain”不等于“每人看完整 Brain”

允许动态/逻辑 view 不推翻上一轮的单一 Brain 抽象：

- 注册、schema、实现和 auth 仍只有一份；
- view 只引用稳定 operation/tool identity，不复制 handler；
- Full Wire 仍用于兼容性、审计和管理员诊断；
- session view 是同一 Registry 的投影，不是第二套 MCP API；
- Distribution 只消费版本化 Brain/Profile release 与 EntrypointSpec，不读取 Brain 源码。

## 8. 命令流程应该怎样进入披露编译

### 8.1 命令不是工具组的别名

命令表达用户任务，Tool View 表达完成该任务所需的机器能力。两者是编译关系，不应一一硬编码：

```text
/do → intent:advance-work
    → selected profiles + project context
    → oc.do（确认前）
    → oc.worker / domain view（确认并进入执行后）
```

同一个 `/do` 在“预演计划”和“当前 session 执行 Card”阶段需要不同 view；同一个 `oc.worker` 又可由
`/next` 人工接手或 Runner 自动领取触发。

### 8.2 P4 要重新检查命令心智，但不从删命令开始

当前命令面有四个默认交互入口：`/ask`、`/do`、`/result`、`/next`；有 `/learn`、`/brain` 两个横切入口；
还有 `/team`、`/work`、`/project`、`/ocgoal` 四个显式 Domain 前门。

调研顺序应是：

1. 用用户任务表判断每条入口是否有独立心智；
2. 统计实际用户在自然语言下是否能稳定进入同一语义；
3. 比较 CC slash command、Codex skill/plugin、Hermes profile 的原生交互差异；
4. 定义跨 Hand 的语义契约，再决定某个目标上是 command、skill、profile 还是自然语言路由；
5. 最后才决定合并、保留、隐藏或增加入口。

禁止因为内部有十个 command specs，就让用户先学十个名词；也禁止为了表面“只剩一个命令”把所有语义重新
塞回一段不稳定的大 prompt。

## 9. 成本必须成为一等收据

### 9.1 统一 Interaction Receipt

每个真实 Agent invocation 至少记录：

```yaml
schema: oc.interaction-receipt/1
run_id: ...
suite: mode-b/s2
hand: claude-code
provider: tencent-tokenhub
model: hy3
profile_refs: [...]
intent: advance-work
tool_view:
  id: ...
  tool_count: 18
  schema_bytes: 32000
requests: 4
turns: 4
usage:
  input_tokens: ...
  cache_read_input_tokens: ...
  cache_creation_input_tokens: ...
  output_tokens: ...
latency_ms: ...
estimated_cost:
  currency: CNY
  amount: ...
  price_revision: ...
result: pass
```

收据必须来自 adapter/router/provider 的真实 usage，不能用字符数估算冒充账单真值。估算可以作为缺失时的
降级，但要标 `estimated:true`。

### 9.2 预算必须从可复核 receipt 产生

不再把 cold ≤12 tools、Mode B ≤3M tokens 或 ≤¥2 当作先验产品常量。第一轮只钉两条硬门：required
deterministic gate 为零模型调用；live smoke 必须显式声明 request/token/latency 上限。其余阈值在五条固定
journey 上做 Full/Native/Projected 对照后批准，并同时守任务成功率与用户操作预算。

### 9.3 测试费用分层

```text
Tier 0  static/unit/contract       每次提交，零模型
Tier 1  dry deterministic E2E      每次提交，零模型
Tier 2  live smoke                 PR/部署，极少真实请求，有硬预算
Tier 3  focused live journey       相关模块变更时，只跑受影响旅程
Tier 4  full live                  nightly/release/人工显式触发
Tier 5  endurance/provider matrix  条件触发，不属于普通全量
```

任何 suite 超过预算必须 fail closed，并输出“已花多少、为什么停止”，不能等到账单耗尽才发现。

## 10. 对现有一级模块的预期影响

### 10.1 Domain

- 保持 `DomainDefinition → concrete Manager → DomainSurface` 派生关系；
- operation/resource stable refs 继续作为 Tool View 的语义输入；
- 不引入 Hand、endpoint、command 文件或 token 预算；
- 若需要 operation group，应作为可验证的语义标签，而不是目标厂商 allowlist。

### 10.2 Team

- Team 继续只表示 Business Role/Skill/Resource/selector/binding/hand；
- `hand` 必须保留，继续决定 Business Profile 适用范围；
- Team 不持有 Brain tool schema，不重新吸收 command/hook/materialize；
- Business Profile 的 OC 基础操作需求可以由统一角色类型/交互契约补齐，不应让每个 Team Role 手抄 125 个 tool 名。

### 10.3 Agent Profile

- 成为 ProfileNeeds 的主要编译输入；
- System Profile 可直接由已有 Domain operation/resource refs 产生 domain view；
- Business Profile 的 connector 需求已使用稳定 OperationRef；基础交互需求由 Entrypoint view 组合；
- 保持 `identity`、`requirements`、`applicability.hands` 的核心边界；
- 不放 endpoint、secret、厂商路径。

### 10.4 Brain MCP

- SurfaceRegistry 继续持有 Full Registry；
- 继续发布 OperationRef/ResourceRef 到 wire name/schema 的完整版本化 manifest；
- 只有客户端刷新原型证明必要且可互操作时，才研究按 session 返回 `tools/list` 子集；
- handler、auth、scope、approval、audit 继续只有一份；
- Full Wire fixture 与 view fixture 分开验证，不能用 view 替换全局兼容基线。

### 10.5 Distribution

- 继续消费 AgentProfileRelease + Brain manifest + Distribution-owned EntrypointSpec；
- 安装完整 connector，并在 plan/adapter 中表达最小 cold/base view；
- CC/Codex/Hermes adapter 分别验证原生支持，不能假设同一种热加载机制；
- 用户文件保护、owned ledger、no-op、upgrade、rollback 不退化；
- runtime 不执行 source compiler；InstallationPlan 与 RenderedTree 保持类型分离。

### 10.6 Runner / WorkItem

- Card tool policy 继续约束 shell/network/filesystem；
- 可以作为 TaskGrant 输入进一步收窄 session view；
- 不能由 Runner 发明第二套 Profile 或 Domain 权限；
- 自动执行 receipt 必须纳入相同 token/cost 账本。

### 10.7 是否新增一级目录

本 topic 暂不预设新增 `interaction/` 或类似一级目录。先做对象与 owner 分析：

- 用户 command spec 目前属于 Distribution entrypoint；
- ProfileNeeds 属于 Agent Profile；
- logical view compilation 属于 Distribution plan；Brain 只持有 wire binding；
- target activation 属于 Distribution；
- usage receipt 可能属于独立 verification/observability contract。

只有出现一个有独立真相、生命周期和消费者边界的新对象时，才新增一级模块；不要为了把文件放整齐先造概念。

## 11. 修订后的实施顺序与状态

### P0：事实与架构校正 —— 已完成

- 复核三端真实 schema defer/allowlist 行为，撤销“wire bytes = 每轮成本”前提；
- 修订 ADR 0117 和现行设计，明确逻辑披露落入既有 Distribution plan；
- 保留 Full Registry、Disclosure 与 Authorization 三条边界。

### P1：上游逻辑契约 —— 已完成

- Profile 增加有界 `discovery_description`；
- Team connector allow 编译为稳定 OperationRef，Brain manifest 持有 wire binding；
- 10 个 EntrypointSpec 声明 Profile/Operation/Resource requirements；
- dangling ref、描述预算和 connector parity 均有 fail-closed 校验。

### P2：resolve → plan → render —— 已完成

- 新增 `ResolvedEntrypoint`，不新增顶层模块；
- `InstallationPlan` 只持有语义 intent，`RenderedTree` 才持有 bytes；
- `oc.target/2` 细分 native/emulated/unsupported capability；
- 三端用同一 entrypoint logical golden，自验证 plan digest。

### P3：安装期与 cold/base adapter —— 已完成第一阶段

- target-neutral lifecycle policy 已从 Claude Code 私有目录提出；
- Codex 生成官方 `.mcp.json`/`enabled_tools` 形状并安装 SessionStart plugin hook；
- Hermes 初始 Brain view 有界，Entrypoint Skill 安装一份后由各 Profile 原生共享；
- Claude Code 复用原生 schema defer；精确 operation filter 与 human status 明确记为 unsupported，不伪装成 emulation；
- 三端 package 的 apply/no-op/upgrade/rollback/native discovery 已验证。

### P4：Interaction Receipt 与用户 golden journeys —— 收据第一阶段完成，journey 待实施

- `e2e/lib/interaction_receipt.py` 已定义 `oc.interaction-receipt/1`，从真实 Claude
  stream-json transcript 规范化 provider/accounting、cache/input/output usage、turn、latency
  与结果；未知 accounting 只记 token，不估现金；只有明确 `provider-cash` 才保留 provider
  报告的 USD cost；subscription 也保留 `provider_reported_cost_usd` 作为原始 provider meter，
  不把它升级成 OC 的现金估算；
- Mode-B actor 已在每步旁路写入 `${label}.receipt.json`，不把成本混进给人看的 condensed transcript；
- `e2e/tests/selftest_interaction_receipt.py` 覆盖 cache 字段、subscription usage-only、provider-cash
  cost 与负数 fail-closed；
- `e2e/tests/selftest_golden_journeys.py` 已固定首次上手、`ask`、`do`、`next`、worker 领卡五条
  用户语言 journey，并验证每条绑定一个现存短入口；这只是 deterministic gate，尚未冒充 live
  模型体验结果；
- `e2e/tests/selftest_golden_journey_targets.py` 已把五条 journey 绑定到三端实际
  `InstallationPlan.disclosure.views`，验证逻辑 view 跨端一致，差异只能发生在 renderer/adapter；
- 已完成一次真实 Claude Code `/one-creator:do` smoke：5 turns、provider-reported `$0.3805175`，
  收据记录为 subscription usage-only；结果因 fixture/权限门失败而非命令包加载失败。真实 smoke
  同时确认 Claude plugin 的原生命令调用是 namespaced，不能在 `--plugin-dir` 路径把 `/do` 当作有效
  命令；后续 live journey 按 target-native invocation 记录；
- 同时记录操作预算、首次有用反馈、loaded body/schema、turn/token/latency；
- 验证待决/漂移/进度是否通过各端 human UI 到达用户；缺失时再设计 target status adapter；
- 默认 deterministic gate 零模型，live journey 显式预算并可中止。

### P5：同会话精确刷新 —— 有条件实施

三个 target 当前都诚实声明 `session_refresh: unsupported`。先用 P4 收据判断 cold/base view 是否已解决主要
成本；只有 selected Profile/Entrypoint 的缺工具或无关 schema 成为显著瓶颈，才实现共享 filter/proxy 或
经过真实客户端验证的 refresh adapter。它消费 InstallationPlan，不成为新真相源，也不改变 Brain auth。

## 12. 测试矩阵

| 层 | 必测内容 | 是否调用模型 |
|---|---|---:|
| schema/unit | logical view 合并、闭包、digest、错误输入 | 否 |
| compiler/golden | Domain/System、Team/Business 代表 Profile | 否 |
| protocol | initialize、tools/list、list change、auth 负例 | 否 |
| adapter install | CC/Codex/Hermes 目标文件与回滚 | 否 |
| deterministic journey | command → intent → expected view | 否 |
| focused live | 代表 Profile 真完成任务 | 是，有预算 |
| cost regression | tool count/schema bytes/token/cost 阈值 | 是，有预算 |
| security | 未披露但越权直调仍被 Brain 拒绝 | 可先无模型 |
| compatibility | Full Wire intentional diff、旧安装升级 | 否 |

至少选择以下代表样本：

1. cold session：只知道 OC 基础入口；
2. `project-manager`：System Profile，只看到 project domain view；
3. `dev`：Business Profile + worker view + 必要 leaf MCP；
4. `/do`：确认前后 view 有可解释变化；
5. `/next`：只读 inbox，用户确认后才获得变更能力；
6. Runner Card：CardPolicy 与 ProfileNeeds 交集；
7. 跨项目/跨 principal：即使猜到隐藏 tool 名也无法越权；
8. provider/cache 关闭：费用上界仍受预算保护。

## 13. 不变量与明确不做

### 13.1 不变量

1. 用户只感知 `curl oc`、`oc`、稳定命令/自然语言和结果，不感知内部编译链；
2. Brain 保持单一 handler/auth/audit 权威；
3. logical view 是 Full Registry 投影，不复制 API 实现；
4. Team Core 的 Role/Skill/Resource/selector/binding/hand 不因成本优化改模；
5. Domain concrete Manager 派生与 DomainSurface 不受 Hand 逻辑污染；
6. Agent Profile 不持有 endpoint/secret/vendor 路径；
7. Distribution 不读取 Domain/Team/Brain source，只消费版本化 release；
8. 隐藏工具不替代 authorization；
9. 任何省钱路径不得静默降低真实用户流程或安全测试覆盖；
10. 费用与交互改动必须有 before/after receipt，而不是主观声称“更轻”。

### 13.2 本 topic 暂不做

- 不重做 `infra up/install`；
- 不改变 WorkItem/Card/DAG 真相模型；
- 不为了工具更少拆出多套 Brain handler；
- 不在没有三 Hand 原型证据前锁定 MCP view 传递机制；
- 不立即删除任何用户命令；
- 不把所有能力搜索再做成一个无边界的超级 router prompt；
- 不把 E2E 改成全 mock 并宣称真实 Agent 已验证。

## 14. 下一 session 必须回答的关键问题

### 用户与命令

1. 用户心中最稳定的 4～6 个任务是什么？
2. 哪些需要显式命令保证语义，哪些自然语言更自然？
3. Domain 前门是专家入口、渐进披露入口，还是内部分类泄漏？
4. 用户何时需要知道 Profile 被选择/切换？
5. 能力不足时应自动扩展、建议扩展还是请求批准？

### Session 与协议

6. CC、Codex、Hermes 是否真的支持在不重启整个用户 session 的情况下变更 MCP 可见 tools？
7. MCP 标准能力与各客户端扩展分别是什么？
8. profile/project/card identity 应通过 credential、session、server alias、header 还是其他机制进入 view compiler？
9. `tools/list` 子集变化怎样触发客户端刷新，断线后怎样恢复？
10. Full Wire、管理员 view、用户 view 怎样同时 version/audit？

### 成本与测试

11. provider 返回的 cached/input/output usage 是否与 TokenHub 账单一致？
12. 125 tools 中哪些从未在真实旅程调用，哪些是所有 session 的高频基础？
13. token 的主要来源是 schema、Profile/Skill、工具结果、历史还是重试？
14. 限制 turns 与缩小 tools 哪个对成功率/成本的 Pareto 更好？
15. 一次 PR smoke 和一次 release full 的人民币预算分别应该是多少？

## 15. 下一 session 的建议开场顺序

不要重做 P0–P3，也不要另建 ToolView/Disclosure 模块。直接从 P4 开始：

1. 读本文件的实施 ledger、[disclosure-plane.md](../design/disclosure-plane.md) 与迁移后审计；
2. 定义 `InteractionReceipt` 的 provider/accounting provenance 和零模型 fixture；
3. 固定首次上手、`ask`、`do`、`next`、worker 领卡五条用户 journey；
4. 先跑 deterministic logical-view/安装行为，再显式申请并限制 live smoke 预算；
5. 用收据决定是否进入 P5；没有显著瓶颈就不增加 proxy/runtime 层。

在 P4 完成前，不修改 Brain 生产 `tools/list`，不删除命令，也不把 `session_refresh: unsupported` 改成未经
真实客户端证明的 emulation。

## 16. 主题完成标准

只有同时满足以下条件，才能认为“交互使用及成本优化”完成：

1. 新用户不理解内部模块也能完成接入、提事、推进、读结果、处理待决项；
2. CC、Codex、Hermes 对同一用户任务保持同一语义；
3. cold/profile/task 三阶段都有明确、可观测的渐进披露；
4. 普通 session 不再默认携带 Brain Full Registry；
5. Full Registry、Tool View、authorization、CardPolicy 四者边界有契约测试；
6. 代表旅程成功率不下降，操作预算不增加；
7. Mode B raw tokens 与现金估算至少达到经批准的下降目标；
8. 每次 live suite 有真实 usage/cost receipt 与硬预算；
9. 默认提交门零模型费用，focused/full live 有明确触发策略；
10. 生产升级、回滚、resume/reconnect 与跨项目安全全量通过。

## 17. 关联文档

- [命令面](../design/command-surface.md)
- [Disclosure Plane](../design/disclosure-plane.md)
- [Agent 接口编译架构](../design/agent-interface-compilation.md)
- [顶层模块架构](../design/top-level-module-architecture.md)
- [Context Interface](../design/context-interface.md)
- [使用深度与命令面规格](usage-depth-and-command-surface-spec-and-plan.md)
- [Agent 接口编译架构实施计划](agent-interface-compilation-implementation-plan.md)

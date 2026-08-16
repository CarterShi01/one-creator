---
doc: topic-brief
title: "OC 交互使用与成本优化——用户视角、命令流程与渐进式披露"
status: proposed
owner: architect
summary: "从用户只感知 curl oc、oc 命令和当前 Hand session 出发，统一研究交互流程、命令心智、Agent Profile 激活、MCP Tool View、上下文成本与 E2E 费用；以外向内推导替代从内部模块拼 UI。"
design_refs: ["command-surface", "disclosure-plane", "agent-interface-compilation", "context-interface", "top-level-module-architecture"]
last_reconciled: "2026-08-16"
---

# OC 交互使用与成本优化

> 这是下一轮独立 session 的**主题启动文档**，不是已经批准的终态设计，也不授权立即大改协议。
>
> 新 session 应先从用户流程和真实成本建立基线，再向内推导 Agent Profile、Brain MCP、Distribution、
> Domain、Team 与 Runner 的改动。不要从“怎样把 125 个 tools 分组”开始，那会再次由内部结构反推用户界面。

## 0. 先给结论

上一轮完成了 OC Agent 接口编译架构：

```text
Domain / Team truth
  → Brain MCP machine surface + Agent Profile identity surface
  → Distribution resolve/render/package/apply
  → Claude Code / Codex / Hermes
```

这一轮要解决的是它的下一层问题：**编译后的 Agent 接口虽然边界清楚了，但交互披露仍然过宽。**

当前 OC 把完整 Brain 注册表作为每个目标 Hand 的基础依赖。以 Claude Code 为例，一个真实 OC session
实际发现 160 个 tools，其中 125 个来自 Brain MCP；Brain 这 125 个 tool descriptor 的紧凑 JSON 已有
105,616 bytes，粗略约 2.6 万 tokens。它们通常在 session 启动时发现一次，但会作为可用工具定义参与
后续模型请求；稳定前缀可能命中缓存，仍然占上下文并产生缓存 token。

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
| 一个 cold session 首先应该知道什么 | 当前主要由目标客户端和全量插件决定 |
| 选中 Profile 后应新增看到什么 | Profile requirement 尚未编译成 session Tool View |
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

当前线上/发布基线：

- Brain MCP：125 tools、22 resource templates；
- Claude Code 一次真实 Mode B session：160 个可用 tools，其中 Brain MCP 125 个；
- 同一 session 初始化了 15 个 MCP servers，除 Brain 外还包括 Context7、GitHub、Chrome、a11y、
  Playwright、Serena、shadcn 等；
- 仅 Brain 125 个 tool descriptors：99,078 characters / 105,616 UTF-8 bytes；
- Claude Code 的 `--allowedTools`、OC 的 PreToolUse squad gate 可以拦调用，但**不会从模型上下文删除
  已发现的 tool schema**。

这些数字可以从以下真相复核：

- Brain 数量：[inventory.json](../../brain-mcp/app/semantic/dist/inventory.json)
- MCP wire fixture：[mcp-wire-baseline.v1.json](../../brain-mcp/tests/fixtures/mcp-wire-baseline.v1.json)
- Brain 被强制作为每个 Profile 的基础依赖：
  [release_resolver.py](../../distribution/resolve/release_resolver.py)
- Claude/Codex 把所有适用 Profile 的 server 合并成一个目标级 `.mcp.json`：
  [renderer.py](../../distribution/render/renderer.py)
- 当前两阶段策略明确是“全局物化在先、PreToolUse 再收窄”：
  [team.md](../../distribution/entrypoints/specs/team.md)

### 2.2 当前费用样本

`e2e/report/mode-b/final-green-2-20260816` 的真实 Claude Code result receipts 汇总：

| 项目 | tokens |
|---|---:|
| 普通输入 | 3,963,713 |
| 缓存读取输入 | 5,885,888 |
| 输出 | 70,974 |
| 原始合计 | 9,920,575 |

当前 `tc-code` 与 `brain-model` 都路由到腾讯 TokenHub `hy3`。按 2026-08-16 官方价格
（普通输入 1 元/百万、缓存 0.25 元/百万、输出 4 元/百万）估算，这一轮约 5.72 元；若套餐按原始
token 扣额度，则一轮约消耗 992 万额度。此前同日 `final-green-1` 又消耗约 941 万原始 tokens。

这不是“一个测试问答”的费用。Mode B 内含多条真实用户旅程、resume、子 Agent 和工具循环；单个执行
可达 19～23 turns。Runner full、Hermes 定向验证、Hand smoke 与失败重试还会继续增加请求。

官方计费参考：<https://cloud.tencent.com/document/product/1823/130055>

### 2.3 当前观测还不完整

目前 Claude Code 最终 `result` event 能给出聚合 usage，但中间 assistant event 的 usage 常为 0；
Hermes/OpenAI-compatible 路径没有统一把上游 usage 写进 Runner/E2E receipt；路由访问日志能数请求，不能
可靠还原每个 suite 的 token。

因此，上述数字足以证明量级和结构问题，却还不能形成长期成本账本。新 topic 的第一步必须补观测，不能
边改边靠账单猜测。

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

下一 session 先用真实用户语言建立任务表：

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

### 6.1 Agent Profile 已有需求，但没有编译成 Tool View

System Profile 已经包含稳定的 Domain operation refs。例如 `project-manager` 只要求
`domain://project/operation/upsert` 与 `context-update`；`goal-manager` 也有自己的有限 operation 集。

但 Distribution 当前只用这些 refs 验证依赖闭合，再把对应 server 加入目标配置。由于 Brain 被规定为每个
Profile 的基础依赖，最终粒度停在“是否连接 Brain server”，没有继续编译到“在这个 session 里披露 Brain
的哪些 tools/resources/templates”。

Business Profile 同样只描述业务角色、Skill、服务件和适用 Hand，没有统一声明 OC worker/control 操作需求。
结果是基础 Brain connector 替所有 Business Profile 暴露完整 wire。

### 6.2 目标 adapter 做的是 server union

Claude/Codex renderer 会把所有适用 Profile 的 server 合并成一个 `.mcp.json`。这保证了安装完整和 no-op
协调，却把“安装可用”与“session 全部可见”绑定在一起。

Hermes 已能给每个 Profile 生成自己的 `config.overrides.yaml`，因此 leaf MCP server 比 CC/Codex 更窄；
但其中的 Brain 仍是完整单端点，进入 Brain 后仍看到 125 个 tools。

### 6.3 运行期 gate 太晚

PreToolUse squad gate、principal auth、project scope、Card policy 都很重要，但发生在模型已经看见并选择工具
之后。它们解决“能不能执行”，不解决“模型为什么需要先读到这 125 份说明”。

## 7. 候选终态：Full Registry 与 Session Tool View

### 7.1 保留完整权威，增加可见投影

```text
Brain SurfaceRegistry（完整 125+ 注册表）
        │
        ├── Full Wire Contract / audit / compatibility
        │
        └── Tool View Compiler
              inputs:
                principal
                hand
                project
                intent/command
                active profiles
                optional WorkItem/Card policy
              output:
                session-visible tools/resources/templates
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

### 7.3 仍需调研的协议落点

下一 session 不要直接决定实现方式，先对 CC、Codex、Hermes 做最小原型比较：

| 方案 | 形状 | 优点 | 风险/待证实 |
|---|---|---|---|
| A. Brain 动态 `tools/list` | 同一端点按 scoped session/credential 返回不同 view | 保留单端点与单一 wire owner | MCP client 如何传稳定 profile/session 身份；list change 支持差异 |
| B. 逻辑 MCP views | 同一 Brain 服务暴露少量逻辑 server/view | 客户端兼容性直观 | 容易重新长成多个端点/重复 API；切换与安装复杂 |
| C. adapter/client 侧过滤 | Distribution 生成 Hand 原生 allowlist | Brain 无需感知厂商 | 各 Hand 支持不一致；可能只拦调用不删 schema |
| D. 小 base + 按需连接 | cold session 只连 base，需要时加载 view | 成本最低、渐进感最强 | session 热加载能力与 UX 需要逐 Hand 验证 |

选择标准按顺序是：用户无感、协议正确、单一权威、服务端可审计、三 Hand 可实现、token 实测下降、失败可回滚。

### 7.4 “一个 Brain”不等于“每人看完整 Brain”

允许动态/逻辑 view 不推翻上一轮的单一 Brain 抽象：

- 注册、schema、实现和 auth 仍只有一份；
- view 只引用稳定 operation/tool identity，不复制 handler；
- Full Wire 仍用于兼容性、审计和管理员诊断；
- session view 是同一 Registry 的投影，不是第二套 MCP API；
- Distribution 只消费版本化 view contract，不读取 Brain 源码。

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

### 8.2 下一 session 要重新检查命令心智，但不从删命令开始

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

### 9.2 初始预算假设

以下是新 session 用来做实验的目标，不是未经实测就锁死的产品常量：

| 指标 | 当前样本 | 第一阶段目标假设 |
|---|---:|---:|
| cold OC session 的 Brain tools | 125 | ≤ 12 |
| cold Brain descriptor 粗略 tokens | ~26k | ≤ 8k |
| 普通 Profile session tools | 125 + leaf | ≤ 25 |
| Mode B full raw tokens | ~9.9M | ≤ 3M |
| Mode B 现金估算 | ~¥5.72 | ≤ ¥2 |
| 每次提交的 required E2E 模型费用 | 不稳定 | ¥0，全部 offline/dry |
| PR/部署 live smoke | 多条真实链混跑 | 固定 request/token/cost 上限 |

预算需要按“用户任务是否完成”校准。若 12 个 base tools 无法稳定路由，就调整 view，而不是为了指标让用户
承担更多步骤。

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
- Business Profile 需要明确最小 OC 交互需求，但仍以稳定 intent/group/ref 表示；
- 保持 `identity`、`requirements`、`applicability.hands` 的核心边界；
- 不放 endpoint、secret、厂商路径。

### 10.4 Brain MCP

- SurfaceRegistry 继续持有 Full Registry；
- 新增或明确版本化 Tool View projection/compiler；
- 研究按 session/principal/profile/project 返回 `tools/list` 子集的协议方式；
- handler、auth、scope、approval、audit 继续只有一份；
- Full Wire fixture 与 view fixture 分开验证，不能用 view 替换全局兼容基线。

### 10.5 Distribution

- 继续只消费 AgentProfileRelease + Brain manifest/view contract；
- 从“把所有 server union 到目标”演进到“安装完整 connector，激活时表达最小 view”；
- CC/Codex/Hermes adapter 分别验证原生支持，不能假设同一种热加载机制；
- 用户文件保护、owned ledger、no-op、upgrade、rollback 不退化；
- runtime 不执行 source compiler。

### 10.6 Runner / WorkItem

- Card tool policy 继续约束 shell/network/filesystem；
- 可以作为 TaskGrant 输入进一步收窄 session view；
- 不能由 Runner 发明第二套 Profile 或 Domain 权限；
- 自动执行 receipt 必须纳入相同 token/cost 账本。

### 10.7 是否新增一级目录

本 topic 暂不预设新增 `interaction/` 或类似一级目录。先做对象与 owner 分析：

- 用户 command spec 目前属于 Distribution entrypoint；
- ProfileNeeds 属于 Agent Profile；
- Tool View projection 属于 Brain；
- target activation 属于 Distribution；
- usage receipt 可能属于独立 verification/observability contract。

只有出现一个有独立真相、生命周期和消费者边界的新对象时，才新增一级模块；不要为了把文件放整齐先造概念。

## 11. 推荐实施顺序

### W0：只补观测，不改变行为

产物：

- 三 Hand 的 session-init inventory：servers/tools/schema bytes；
- 每个真实 invocation 的 request/turn/token/cache/output/cost receipt；
- Mode B、Runner、release smoke 按 case 的成本瀑布；
- 能把 provider 账单时间窗与本地 run-id 对上的审计字段。

退出门：同一 run 的客户端、路由和 provider 三方数值差异可解释；缺 usage 时响亮降级。

### W1：用户任务与命令交互契约

产物：

- 用户任务清单、触发方式、首次有用反馈和操作预算；
- `/ask` `/do` `/result` `/next`、横切入口与 Domain 前门的去留判据；
- CC/Codex/Hermes 同语义、不同原生形态的交互矩阵；
- 典型失败、取消、恢复和能力缺口流程。

退出门：不提内部模块名也能完整讲清用户如何接入、推进、理解结果和处理待决项。

### W2：Tool View 契约与 shadow compiler

产物：

- `ToolView` schema、stable ref、digest、source provenance；
- Base/Profile/Intent/Task/Extension 五类输入的合并规则；
- System Profile 与 Business Profile 代表样本；
- Full Registry → view 的 drift/closure/golden tests。

shadow 阶段只生成和比较，不改变线上 `tools/list`。

退出门：十个 Domain operator 与核心 Business Profile 都能产生非空、闭合、确定性的最小 view；任何未解析
operation fail closed。

### W3：Brain runtime disclosure canary

先在隔离 endpoint/session 做一种方案的协议原型，至少验证：

- MCP initialize / tools-list / list-changed 行为；
- 同 principal 不同 profile 的 view 隔离；
- view 缩小不改变服务端 auth 结果；
- reconnect/resume 后 view identity 不漂；
- 无 view/伪造 view/过期 view fail closed 或回到明确的安全基础面，不能静默 full fallback。

退出门：真实客户端看到的工具数和 schema bytes 与 receipt 一致，模型仍能完成代表任务。

### W4：按 Hand 逐个接入

建议顺序：

1. Hermes：已有 per-profile config，最适合验证 profile view；
2. Claude Code：插件、subagent、resume、PreToolUse 和缓存行为最完整；
3. Codex：验证 plugin/skill 与 MCP 配置的原生边界；
4. Cursor/future Hand：只在公共契约稳定后接入。

每只 Hand 都要独立证明 install/no-op/upgrade/rollback/session restart，不允许一个 adapter 的能力定义公共语义。

### W5：命令流程接入渐进披露

在 W1 语义稳定后，让 intent/command 驱动 view 切换；先做 `/do` 和 `/next` 两条高频、工具差异明显的链，
再扩展 `/ask` `/result`、横切入口和 Domain 前门。

退出门：用户操作预算不增加，首次有用反馈更快，工具数和 token 显著下降。

### W6：E2E 分层与费用硬门

- 默认 `run-all` 不得隐式进入 Tier 4；
- live suite 必须显式 flag、run-id、provider、预算；
- budget 超限立即停止后续模型请求，但保留清场和 receipt；
- retry 只重跑失败 case，不重跑已绿的大批次；
- required deterministic gate 不能因“省钱”变成 skip。

### W7：生产切换与旧全量 union 退役

按 Hermes → CC → Codex canary 切换。观察至少一个完整发布周期后，删除 runtime full fallback 和不再使用的
全量 server union 路径；保留显式管理员 Full Wire 诊断入口。

## 12. 测试矩阵

| 层 | 必测内容 | 是否调用模型 |
|---|---|---:|
| schema/unit | ToolView 合并、闭包、digest、错误输入 | 否 |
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
3. Tool View 是 Full Registry 投影，不复制 API 实现；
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

## 15. 新 session 的建议开场顺序

不要从头重做上一轮架构摸排。按以下顺序继续：

1. 读本文件；
2. 读 [command-surface.md](../design/command-surface.md) 与
   [disclosure-plane.md](../design/disclosure-plane.md)；
3. 读 [agent-interface-compilation.md](../design/agent-interface-compilation.md) 中 Agent Profile、Brain、
   Distribution 边界；
4. 直接采集一份 CC、Codex、Hermes 的 session-init/tool inventory；
5. 用现有 Mode B receipt 建立按 case 的成本瀑布；
6. 先交付 W0 baseline 与 W1 用户任务图，再讨论 ToolView schema；
7. 任何代码改动前写一份小 ADR，明确选择的是协议机制还是仅实验 adapter。

新 session 的第一个可交付物建议是：

```text
《OC 用户交互与 Session 披露基线》
  A. 8 条用户任务 journey
  B. 三 Hand 当前启动/每轮上下文构成
  C. 每条 journey 的操作预算与机器预算
  D. 125 tools 的真实使用频率/归属/必要阶段
  E. 3 种 Tool View 协议原型的可行性矩阵
```

在这份基线完成前，不修改 Brain 的生产 `tools/list`，不删除命令，不改变 Agent Profile 核心 schema。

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

---
doc: research
title: "Distribution / Agent Profile / Team 大迁移后的渐进式披露审计"
last_reconciled: "2026-08-16"
---

> ⚠️ **历史调研档 · 非现行真相源。** 本文是 2026-08-16 对迁移后实现、发布物、已安装状态和
> 用户旅程收据的一次审计；它纠正主题 brief 的若干基线，但不直接批准实现。当前设计仍以
> [`../design/`](../design/) 为准，新的协议或 owner 变化须另立 ADR。
> 审计基线 commit:`3a92a1c8`。

# 大迁移后的渐进式披露审计

## 0. 结论先行

早先那篇设计找到了，而且原则没有过时：

- 现行设计：[`hand-oc-contact-surface.md`](../design/hand-oc-contact-surface.md)
- 当时的暴露面审计：[`hand-materialization-surface-audit.md`](../briefs/hand-materialization-surface-audit.md)
- 当时的执行计划：[`hand-oc-contact-surface-implementation-plan.md`](../briefs/hand-oc-contact-surface-implementation-plan.md)

它真正有价值的不是“6 个命令”或“32 个 tools”这些历史数字，而是两个不变量：

1. **能问的就别推。** L0 只告诉模型“能问什么”，正文、角色边界、任务材料在被选中时才进入
   context；命令/Skill 的短描述是入口，正文是按需内容。
2. **通道按接收者切。** 给人的注意力信号走 UI/statusline；给模型的导航、工作流、任务材料按阶段
   进入；执行授权与审计根本不靠 prompt 承载。

本轮补做大迁移考古后的核心判断是：**大迁移没有破坏 OC 的一级模块边界，但只完成了披露编译的
骨架，若干旧语义没有穿过新 release/IR。** 本文初稿把“按 Hand 原生编译”放得过重，容易演变成三套
披露语义，甚至在既有 `ResolvedProfile` / `InstallationPlan` 旁再造一个平行 `DisclosurePlan`。这两条路都
不对。

终态应先定义一份与 Hand 无关的逻辑披露契约，再由 Distribution 把它编译到各端：

| Hand | 可利用的目标原语 | Distribution 应编译的目标产物 | 原语不足时 |
|---|---|---|---|
| Claude Code | Agent/Skill/command/hook、Tool Search | 相同 L0 目录、按需正文、同一逻辑 operation view、共享 lifecycle policy 的 CC adapter | 安装 OC filter/proxy 或 lifecycle emulation；required 语义不能静默放宽 |
| Codex | Skill/plugin、MCP `enabled_tools` / `disabled_tools` | 相同逻辑 view 到 `enabled_tools`、Skill 目录和 session adapter | 由 adapter 刷新/代理；不能把静态配置差异上浮成第二套契约 |
| Hermes | Profile/Skill、profile-local MCP config、`tool_search` | 相同逻辑 view 到 profile config、延迟 schema 与 resident adapter | 由 adapter 模拟；不能接受“工具多一点也算一致” |
| 未来 Hand | 目标 capability descriptor | 同一 InstallationPlan 的新 renderer/runtime adapter | required feature 为 `unsupported` 时编译失败 |

一句话修正：

> **三端在相同生命周期状态下必须得到同一组逻辑 ProfileRef / OperationRef / ResourceRef 和同一份最小
> L0；不同的只是 Distribution 选择 native、emulated 或 fail-closed 的物理实现。** 不要求宿主内核工具和
> 原始字节完全一样，但 OC 自己控制的暴露面、状态转换和用户行为不能因 Hand 改写。

## 1. 本次调研回答什么

基线是 `3a92a1c8`，即最新主题 brief 所在 HEAD。本次做了五类核对：

1. 考古旧设计与旧实施计划，恢复迁移前已经接受的优化原则；
2. 静态审计 Agent Profile release、SurfaceRegistry manifest、三种 Distribution 发布物；
3. 对照已安装状态与客户端原生文档，验证“安装、激活、披露、授权”是否被混为一谈；
4. 用不发送模型请求的客户端探针检查 Claude Code `/context`、`/mcp` 与 Codex allowlist 的真实行为；
5. 重算 2026-08-12 M1–M9 用户旅程收据，核对 token、provider、成本和入口碰撞。

本次**没有**改 Brain、Agent Profile、Distribution、Team 或 Hand 的运行逻辑，也没有触发新的付费模型旅程。

## 2. 旧文章到底说了什么

### 2.1 命令不是 UI 装饰，而是 context 的加载边界

旧设计把手侧信息分为四层：

| 层 | 进入时机 | 内容 |
|---|---|---|
| L0 | 每会话 | 极短命令/角色/能力入口；只回答“能问什么” |
| L1 | 命令或 Skill 被调用 | 工作流正文、角色边界、声明与纪律 |
| L2 | 真正执行某件事 | WorkItem/Card、执行史、相关记忆与材料 |
| L3 | 人随时看 | 待决项与漂移等人类注意力信号；不进入模型 context |

所以“command 是唯一暴露口”的实质并非必须永远只有 slash command，而是：

```text
短描述 / 可搜索标识  = 导航索引
完整正文              = 被选中后加载的内容
当前 Task 资源         = 真正执行时加载的材料
人类状态               = 另一个接收者、另一条通道
```

Codex 当前的官方 Skill 机制恰好再次验证了这套结构：初始只把 Skill 的名称、描述和路径放入模型
context，完整 `SKILL.md` 在选中后读取；官方还为初始 Skill 列表设置 context 预算。换言之，“短入口 +
按需正文”已经是宿主原生设计，不需要 OC 再造一份等价加载器。

### 2.2 历史数字不能直接复活

旧方案中的 6 个命令、`HAND_SURFACE` 32 项和约 1805 字，是 2026-08-08 当时实现的落点，不是今天的
跨 Hand 常量：

- 命令已恢复为 10 个，其中 4 个是显式 Domain 前门；
- Brain wire 已从当时 87 个工具增长到 125 个；
- 当前 persona 中的 `HAND_SURFACE` 已增长到 65 项，且迁移后真正 owner 是 SurfaceRegistry、
  Agent Profile requirements 与 Distribution adapter；
- Claude Code、Codex、Hermes 对“一个工具 schema 何时进 context”的能力已经不同。

因此要恢复的是**分类法和加载原则**，不是把旧清单复制回新架构。

## 3. 迁移后现状

### 3.1 架构结构是绿的，披露编译仍缺一段

设计中的链路已经清楚：

```text
Domain / Team truth
  → Brain SurfaceRegistry + Agent Profile release
  → Distribution resolve / plan / render / package / apply
  → Claude Code / Codex / Hermes
```

结构自测均通过：Distribution v2、Agent Profile、SurfaceRegistry 与 Domain surface 没有发现核心迁移断裂。
当前问题是更窄、也更具体的一段：

- [`release_resolver.py`](../../distribution/resolve/release_resolver.py) 把 `mcp-server://brain` 强制加入每个
  resolved Profile；
- `ResolvedProfile` 已有 `operations/resources/servers`，resolver 也已把 logical ref join 到 Brain manifest；但
  [`renderer.py`](../../distribution/render/renderer.py) 只 union `resolved.servers`，完全不消费
  `resolved.operations`；
- System Profile 已声明 24 个 operation requirements，37 个 Business Profile 的 operation requirements
  却全部为空；Team 原有 `resolve_mcp_allow()` 也没有进入 `role_view()` 和 Agent Profile Release；
- 设计明确存在 `plan` 阶段，当前 `render()` 却直接返回带文件 bytes 的 `InstallationPlan`，target policy、
  disclosure、lifecycle、health/rollback 没有成为可审计的一等 plan；
- 三份 target descriptor 只有 profiles/skills/mcp/commands/hooks 五个粗粒度 capability，renderer 除了
  `profiles == unsupported` 外主要靠 `if target == ...`；`emulated` 目前多是结果标签，不是编译约束；
- 纯粹的 squad runtime policy 已经存在，却物理放在 `distribution/lifecycle/claude_code/lib/`，Codex/Hermes
  没有消费同一状态机；
- Entrypoint 已由 Distribution 拥有，但它的 operation/resource/profile requirement 仍只写在 Markdown
  正文和 wire 名称里，尚未成为可 resolve 的机器契约；
- SurfaceRegistry 能生成完整 wire/client manifest，但还没有完成“Profile/Entrypoint logical
  requirements → target disclosure strategy”的既有 plan 编译；
- 安装完整、模型可见、服务端可执行仍容易在设计讨论里被当成同一集合。

所以这不是“缺少一个新的 Disclosure 模块”，而是上次迁移把正确的类型和目录搬到了位，却没有完成
从需求到 plan 再到 adapter 的语义穿透。旧 `team/materialize` 的混合 Manifest 已被有意拆成
AgentProfileSpec + Distribution ResolvedProfile/Plan；今天若再加一份平行 Disclosure Manifest，正是在
重建已经拆掉的混合层。

当前 Agent Profile release 共 44 个 Profile（37 business、7 system）。Brain wire fixture 是 125 tools、
5 resources、22 resource templates；[`mcp-client-manifest.v1.json`](../../.gen/mcp-client-manifest.v1.json)
包含 22 servers、125 operations、27 resources、21 connectors，文件 228,691 bytes。

### 3.2 三个发布物的静态暴露账

以下数字来自 `distribution/.gen/releases/*.tar.gz` 的实际内容，不代表它们全部会在每个模型请求中出现：

| 目标 | 发布物 | Profile | MCP server | L0/正文要点 |
|---|---:|---:|---:|---|
| Claude Code | 117,038 B | 23 agents | 14 | 23 个 agent description 共 1,779 chars；10 个 command description 共 646 chars；14 个 Skill description 共 3,140 chars |
| Codex | 47,270 B | 3 role Skills | 5 | 10 个 command Skills 的 description 共 506 chars；正文 52,326 chars，按 Skill 使用时加载 |
| Hermes | 69,809 B | 21 profiles | 每 Profile 1–5 | SOUL + Skills 共约 118 KB；按 Profile 独立安装，命令能力降级为 Brain/Profile 语义 |

这里有两个不同方向的事实：

- 命令/Skill 正文总体不小，但它们本来就是 L1，按需加载是对的；
- Claude Code 的 Agent `routing_description` 被 renderer 原样写入 frontmatter，重新引入了旧设计已经处理过的
  L0 回归。现有 [`do.md`](../../distribution/entrypoints/specs/do.md) 仍明确要求 frontmatter 只留极短名、完整
  边界按需读 `team://surface/{project}`，所以这是实现与现行 spec 的直接矛盾。

### 3.3 已安装状态不能和发布目标混为一谈

- Claude Code 发布摘要与当前安装 ledger 一致；当前主机另有一个 user-level Brain 注册，与插件 Brain 重复，
  所以 `/mcp` 看见 15 个 server，而发布物只有 14 个。
- Codex 发布物已生成 5 个 server 与 3 个 Profile，但当前 Linux Codex 没有安装该 plugin，`codex mcp list`
  为空。它更像“发布目标尚未在本机兑现”的验证缺口；实际 Codex target 主要在另一台 Hand，不能把本机空列表
  当成产品行为。
- Hermes 的 21 个 OC Profile 已正确应用；live profile 目录共 48 个，是 Distribution 有意保留 27 个
  unowned/宿主 Profile 的结果。这个 owner 行为正确，但用户看到的 Profile 清单会大于 OC release，需要在
  UX 上区分“OC 管理”与“宿主自带/用户自有”。

## 4. 三种 Hand 的真实披露机制

### 4.1 Claude Code：105,616 bytes 不是每轮常驻 schema

最新主题 brief 目前写道：125 个 Brain descriptor 共 105,616 bytes，通常作为可用工具定义参与后续请求。
这个推断对当前 Claude Code 不成立。

2026-08-16 在当前 repo 的 live `/context` 观测为：

| 类别 | 数量 | `/context` 报告成本 |
|---|---:|---:|
| MCP tools | 172 | 0 tokens |
| Custom agents | 23 | 0 tokens |
| Memory files | 2 | 0 tokens |
| Skills | 37 | 约 3.2k tokens |

172 tools 包括重复 Brain 和其他 user/plugin MCP，并不等于 OC 发布物本身。关键是 Claude Code 的 MCP Tool
Search 默认只在启动时保留工具名/服务器 instructions；具体 schema 在搜索命中、实际使用时进入 context。
官方还支持 `ENABLE_TOOL_SEARCH`、阈值控制、`alwaysLoad` 以及 MCP `list_changed`。当前主机没有自定义
`ANTHROPIC_BASE_URL` 或关闭 Tool Search 的 override，因此走默认延迟路径。

结论：**105,616 bytes 是 Full Registry 规模与潜在搜索空间，不是当前 Claude Code 每轮已付 context 成本。**
Claude Code 的优化重点应从“另造 server-side view”改为：

1. 恢复短 Agent description；
2. 给 Brain 增加简洁、可独立理解的 server instructions，提高 Tool Search 路由质量；
3. 清理重复 server 注册；
4. 记录实际 loaded schema，而不是拿 wire fixture 大小代替请求账。

参考：[Claude Code MCP / Tool Search 官方文档](https://code.claude.com/docs/en/mcp)。

### 4.2 Codex：原生 allowlist 已证实会收窄可见工具

Codex 官方 MCP 配置支持每 server 的 `enabled_tools` allowlist 与 `disabled_tools` denylist。隔离的、未发送
模型请求的 TUI 探针只给 Brain 配置 `enabled_tools=["work_next"]`，`/mcp` 确实只显示 `work_next`；因此它
不只是执行权限闸，而是当前 session 的实际工具投影。

这使 Codex 成为最明确的近期优化点：Distribution 已经有 Profile requirements 和 MCP server config，
却还没有把 operation refs 编译为 `enabled_tools`。无需先改 Brain 协议，就能让普通 Codex Profile 只看到
需要的 Brain 子集。

同时，Codex Skill 本身采用渐进式加载；OC 把 10 个命令投影成 10 个 command Skills 是正确方向，正文
52,326 chars 不是 L0 常驻正文。官方参考：

- [Codex Skills](https://developers.openai.com/codex/skills)
- [Codex MCP 配置](https://developers.openai.com/codex/mcp)

需要保留一个验证缺口：官方文档没有说明 Codex 是否支持 MCP `list_changed` 后的动态 schema 刷新。因此
“同一 server 在 session 中随 intent 热切换 tools/list”不能在没有真实探针前作为 Codex 终态。

### 4.3 Hermes：已经有 Tool Search，但 L0 的 core tools 仍厚

当前 Hermes 根配置启用了 `tools.tool_search.enabled: auto`，阈值为 context 的 10%。安装源码
`/opt/hermes/tools/tool_search.py` 表明：MCP 和非核心插件 tools 可被折叠到
`tool_search/tool_describe/tool_call` 三个桥后，Hermes core tools 不参与折叠。

live 日志已经出现两类激活样本：

- 29 core + 77 deferred，延迟 schema 约 44,734 tokens；
- 26 core + 71/72 deferred，延迟 schema 约 43,802–44,202 tokens。

所以 Hermes 并非“每个 Profile 总是携带完整 Brain 125 schema”。但它的 26–29 个 core tool L0 比旧设计的
“只留入口”仍厚；下一步应测它们是否真的造成成本/路由噪声，以及 Tool Search 对 OC 工具的召回是否稳定，
而不是先再叠一层自有搜索。

### 4.4 Brain 协议准备度

[`brain-mcp/server.py`](../../brain-mcp/server.py) 当前创建 `FastMCP("brain-mcp", host, port)`，没有 server
`instructions`；运行时 capability 也显示 `tools.listChanged=false`。这有两个含义：

1. 对依赖 Tool Search 的客户端，Brain 缺少一段稳定的“我提供什么、该怎样搜索”的发现摘要；
2. 即使未来增加动态 view，当前 server 也不会通知客户端刷新列表。

MCP 稳定规范把 tools 定义为 model-controlled，并用 `listChanged` 表达工具列表变化；但动态列表仍应服从
authorization 与可预测性，不能把任意 session prompt 悄悄变成一套新 wire。参考：
[MCP tools 规范](https://modelcontextprotocol.io/specification/2025-06-18/server/tools)。

短期可先增加静态、前 512 字符自洽的 Brain instructions；动态 `tools/list` 留到客户端兼容性和 identity
传递都被验证之后。

## 5. 回归矩阵

| 旧契约 | 迁移后事实 | 判定 | 后续 |
|---|---|---|---|
| L0 只留入口 | 命令/Skills 仍为短描述 + lazy body | 保持 | 不把正文再塞回常驻 prompt |
| Agent frontmatter 极短，完整边界按需读 | renderer 原样写完整 `routing_description`，23 项共 1,779 chars | **回归** | 编译短 routing description；正文保真不删 |
| 人类待决/漂移走 statusline | v2 migration 会移除 owned legacy `statusLine`，当前无替代 | **回归** | 恢复或用宿主等价 UI 明确替代 |
| SessionStart 只推不可等待的 delta | 当前只保留项目身份等有限 delta；旧恒定祈使句已清 | 保持 | 逐项审查 `board-feedback` 是否真需模型知道 |
| MCP 薄面不等于权限面 | 新 Profile/SurfaceRegistry 已把 auth、scope 与 disclosure 分开 | 结构保持 | 文档与收据继续明确区分 |
| 全量 Brain 工具会造成 CC 常驻 schema 税 | CC Tool Search 已延迟 schema | **历史前提已失效** | 用 loaded schema/usage 实测替代 wire 大小推算 |
| 命令承担稳定用户入口 | 6 个核心动词扩为 10 个，增加 4 个 Domain 前门 | 待 UX 验证，不自动算回归 | 区分默认入口与高级域入口 |
| root 文档只留 glue/pointer | `CLAUDE.md` 从旧基线约 3.2 KB 增至 4.95 KB，但仍主要是使命、索引和按需指针 | 待分项审计 | 不按总字节机械回滚 |
| HAND_SURFACE 可直接做薄面真相 | 旧清单已被新 SurfaceRegistry/requirements 语义替代 | 已过期 | 不复活裸 tool list；从稳定 operation/intent refs 编译 |

这里最重要的辨析是：Brain 从 87 增长到 125 tools 是 registry 规模增长，但在 CC/Hermes 已延迟 schema 的
前提下，**tool 数量本身不再等于每轮 context 成本**。真正的回归必须在“哪段内容实际进入了哪个接收者”上
举证。

## 6. 用户入口重新审视

十个入口不该先按数量裁，而要按用户任务与默认/高级层级判断：

| 用户任务 | 默认入口 | 相邻入口 | 当前碰撞 |
|---|---|---|---|
| 还没决定要不要做，先质询想法 | `/ask` | `/brain` | `/ask` 是 pre-decision critique；`/brain` 是问后台常驻 Agent，需测试自然语言能否稳定分流 |
| 推进一件事 | `/do` | `/work new`、`/work plan` | `/do` 是用户默认编排；`/work` 是显式 WorkItem/Card 域。两者都能建活/落图，description 必须明确默认与高级关系 |
| 看现在轮到自己什么 | `/next` | `/work` 无参 | `/next` 是 human inbox；`/work` 是 worker 领卡。语义不同，但“我的下一步”表面相似 |
| 看完成结果 | `/result` | `/work items` | 前者按用户关注点解释；后者是域对象查询，边界基本清楚 |
| 沉淀经验 | `/learn` | Team draft / notebook | 唯一用户入口，后端分类不应泄漏成命令树 |
| 管明确业务域 | `/team` `/work` `/project` `/ocgoal` | 默认四入口 | 适合作为高级显式前门，不应与首次使用菜单平铺为同一级 |

跨 Hand 也不能要求“同名命令文件”：

- Claude Code 是 slash commands/Skills；
- Codex 当前投影成 Skills，触发语义一致但语法未必是同名 slash command；
- Hermes 发布物明确把 commands 降级为 Brain MCP/Profile/自然语言。

因此要定义的是**语义契约**：用户说什么任务、系统给什么首次反馈、何时要确认、最终返回什么；具体承载物
由 Hand adapter 选择。

现有 M1–M9 旅程还揭示两处可用性证据：

- `/brain` 首次使用者不知道“是否已触发、要等多久”，首次有用反馈契约不够稳定；
- Codex `/work` 因无法从 cwd 确定 project 而停止，错误没有提供下一条可执行路标。

它们不是简单文案问题：前者涉及 resident run 的即时状态反馈，后者涉及 cold session 的最小项目锚。

## 7. 真实收据校正

### 7.1 当前可复核的旅程基线

可复核样本是 2026-08-12 的：

- [`m1-20260812-164102`](../../e2e/report/mode-b/m1-20260812-164102/)
- [`m2m7-20260812-213320`](../../e2e/report/mode-b/m2m7-20260812-213320/)
- [`m8m9-20260812-171721`](../../e2e/report/mode-b/m8m9-20260812-171721/)

11 条 Claude invocation（M1 两条，M2–M8，含 M5/M8 plan）合计：

| 指标 | 值 |
|---|---:|
| model turns | 53 |
| uncached/normal input | 137 |
| cache creation input | 151,888 |
| cache read input | 2,747,000 |
| output | 55,695 |
| duration | 778.834 s |

Codex M9 是单次 turn：`input_tokens=117,073`，其中 `cached_input_tokens=82,688`，输出 941。缓存是 input
的子集，不应把 117,073 与 82,688 再相加成“总 input”。该次临时 Codex 配置连接了完整 Brain，且只实际
调用 `work_next`，是优先验证 allowlist 的强信号。

Claude 样本中 `/do` 执行是最大热点：16 turns、1,365,370 cache-read input、14,084 output、189.762 s。
这说明优化不能只盯 cold schema；长工作流的重复回合、重试、状态转换与输出压缩同样重要。

这些旅程一共只出现 13 种 Brain tools；频率最高的宿主动作是 Bash 11 次、ToolSearch 8 次、
ReadMcpResourceTool 7 次。它支持“按 intent 收窄”的假设，但**不能直接据此生成 allowlist**：未调用可能是
本样本没触发，也可能是工具当时不可见，使用频率无法证明语义必要性。

### 7.2 最新 topic 的成本段目前不可采信

[`agent-interaction-cost-progressive-disclosure-topic.md`](../briefs/agent-interaction-cost-progressive-disclosure-topic.md)
引用的 `final-green-1/2-20260816` 目录不在当前 workspace，也不在 git 历史中，无法复核。更重要的是：

- Mode-B Claude actor 脚本实际调用宿主 `claude -p` / Claude subscription，不是 `tc-code` 的 Tencent Hy3；
- judge 走本地兼容路由，但当前 [`judge.py`](../../e2e/scenarios/lib/judge.py) 丢弃 response usage；
- Hermes/兼容路由、Claude subscription、Codex subscription 是不同 meter，不能统一套一张人民币价表；
- 腾讯 Hy3 官方价格可用于**确实走该 provider 且拿到 usage 的调用**，不能反推所有 Hand 收据。

所以 topic 中“约 9.9M tokens / ¥5.72”不是可追溯的当前基线，应先撤为未证实估算。腾讯价格来源本身可保留：
[腾讯混元 TokenHub 计费文档](https://cloud.tencent.com/document/product/1823/130055)。

### 7.3 Interaction Receipt 必须先记录 provenance

下一版 receipt 至少先解决“这笔 token 到底来自哪里”：

```yaml
hand: claude-code | codex | hermes
adapter: host-cli | openai-compatible | gateway
provider: anthropic | openai | tencent-tokenhub | unknown
accounting: subscription-quota | provider-cash | unknown
model: ...
intent: advance-work
profile_refs: [...]
disclosure:
  advertised_entries: ...
  loaded_tool_schemas: ...
  loaded_skill_bodies: ...
requests: ...
turns: ...
usage:
  input_tokens: ...
  cached_input_tokens: ...
  cache_write_input_tokens: ...
  output_tokens: ...
latency_ms: ...
price_revision: ...       # 仅 provider-cash 且可证明时
estimated_cost: ...       # 明确标 estimated
result: pass | fail | budget-stopped
```

没有 provider + accounting provenance 时，只报告使用量，不报告人民币成本。

当前实现落在验证平 `e2e/lib/interaction_receipt.py`：Mode-B actor 每步旁路写出
`steps/<label>.receipt.json`；`e2e/tests/selftest_interaction_receipt.py` 覆盖 cache、订阅
usage-only、provider-cash 与 fail-closed。五条用户语言旅程及其三端
`InstallationPlan.disclosure.views` 绑定分别由
`selftest_golden_journeys.py` 与 `selftest_golden_journey_targets.py` 做 deterministic gate。
这仍不等价于 live 成功率/成本结论；live suite 必须在显式预算下运行。

2026-08-16 已完成一次真实 Claude Code smoke（使用隔离的当前 Claude release，不写入用户安装）：
`/one-creator:do` 进入新命令包并实际调用 Brain，5 turns，provider-reported meter
`$0.3805175`，receipt 为 `subscription-quota` usage-only。由于 fixture 没有 `array/`/CMake，
且 Bash 不在白名单，结果按硬门记为 fail；这不是成本或披露回归，而是测试输入/权限门的预期结果。
同轮发现 Claude 官方 plugin 的 slash command 必然带 plugin namespace（`/one-creator:do`），
不能把 `--plugin-dir` smoke 中的 `/do` 当作有效调用；这属于 target-native invocation 事实，
后续 live journey 必须使用该命名空间或另行提供 standalone alias。

## 8. 重新定义披露契约

不要先定义七个内部阶段或 12/25 个 tools 的目标值。先按**接收者 × 生命周期**分类：

| 内容类 | 接收者 | 应在何时出现 | 推荐通道 |
|---|---|---|---|
| 产品/能力导航 | model | cold session，极短 | command/Skill/Profile description + server instructions |
| 工作流正文 | model | 用户选择 intent 后 | command/Skill body |
| 角色完整边界 | model | 选角色/路由时 | `team://surface/{project}` 或 Profile body |
| Task/WorkItem/Card 材料 | model | 执行这件事时 | bounded Resource / SessionEnvelope |
| Tool schema | model | 搜索命中或 Profile/Intent 需要时 | Hand-native Tool Search / allowlist |
| 待决、漂移、进度 | human | 有变化时 | statusline/native UI；只有会改变 agent 行为的 delta 才进模型 |
| 权限、scope、Card policy | executor/server | 每次调用/执行时 | auth/policy/runtime gate，不进导航 prompt |
| usage、cost、audit | operator/audit | 调用后 | out-of-band receipt/ledger |

由此得到比 topic P0–P6 更稳定的逻辑层：

```text
N0 导航：我能问什么
N1 选中：这条工作流/这个 Profile 怎么工作
N2 执行：当前 WorkItem/Card 需要什么材料和工具
N3 扩展：出现明确能力缺口时再搜索/加载
H  人类注意力：独立 UI 通道
A  审计与费用：独立 receipt 通道
```

N0–N3 是逻辑契约。它不要求每只 Hand 暴露相同 API，也不要求宿主内核工具占用相同字节；但相同输入和
生命周期状态必须产生相同的 OC logical view。Hand 不支持某个 required 行为时，Distribution 必须选择
明确的 emulation（例如安装 filter/proxy 或 session adapter）或编译失败，不能静默扩大暴露面。

## 9. 建议的调研与原型顺序

### P0 · 先校正基线，不改协议

1. 把最新 topic 的 `design_refs` 补回 `hand-oc-contact-surface`，删除“CC 每轮携带完整 105,616 bytes”前提；
2. 把不可复核的 final-green 成本数字降级为 unverified，接入 provider-aware receipt；
3. 为三只 Hand 生成同口径 disclosure ledger：advertised description、loaded body、loaded schema、实际调用；
4. 选 5 个用户任务固定成 golden journeys：首次上手、`ask`、`do`、`next`、worker 领卡。

### P1 · 先补上游契约，不动目标机

1. Agent Profile identity 增加极短、target-neutral 的 `discovery_description`；保留完整
   `routing_description` 与 instruction content，不让 Distribution 从长文猜摘要；
2. 把 Team 现有 MCP `allow` 从 wire-name glob 迁到 logical connector OperationRef/group；兼容期由 Brain
   connector manifest 提供 `OperationRef → wire_name` 映射，Business Profile 开始真实携带 operation
   requirements；
3. EntrypointSpec frontmatter 增加 ProfileRef/OperationRef/ResourceRef requirements，正文只保留交互工作流；
4. Brain 增加短 discovery `instructions`，但不让它反向读取 Profile；
5. 冻结跨端 logical disclosure golden：同一 project/squad/profile/entrypoint 得到同一组 refs。

### P2 · 补完既有 Distribution plan 阶段

1. `ResolvedProfile` 继续作为两份 release 的 target-neutral join IR；只在同一 resolve 阶段增加
   `ResolvedEntrypoint`，不创建第三个顶层输入或平行 Disclosure module；
2. 把当前 `render() → InstallationPlan(files=bytes)` 拆回设计中的 `plan() → InstallationPlan` 与
   `render(plan) → RenderedTree`；
3. `InstallationPlan` 增加 disclosure views/composition、MCP registrations + operation filters、lifecycle
   bindings、degradations/conformance、health/rollback；目标文件 bytes 属于 RenderedTree/package；
4. target descriptor 升级为细粒度 capability：profile/entrypoint discovery 与 body load、MCP operation
   filter/schema defer、session refresh、human status、usage receipt；每项只能 native/emulated/unsupported；
5. required feature unsupported fail closed，emulated 必须记录 adapter 和可验证行为。

### P3 · 安装同一策略的薄端适配器

1. 把 `squad_policy.py` 的纯状态机移到 Distribution target-neutral lifecycle policy；CC/Codex/Hermes 只留
   薄 trigger/config adapter；
2. Codex adapter 把 logical operation view 编译为官方 `enabled_tools`/`disabled_tools`，并处理 session
   边界刷新；
3. Claude Code/Hermes 若原生 search/config 只能延迟 schema、不能精确表达同一 view，则由 Distribution
   安装共享 OC MCP filter/proxy；它消费编译后的 plan，不成为新的 source of truth；
4. 所有端用同一组 golden journeys 比较 logical refs、L0 budget、loaded bodies/schemas 与行为；宿主 core
   overhead 单独记账；
5. 客户端 filter 只表达 disclosure/activation，服务端 auth/scope/approval 测试保持不变。

## 10. 验收指标与停止条件

每个原型同时看四类指标，避免只把 token 压低：

| 类别 | 指标 |
|---|---|
| 用户 | 首次有用反馈时间；需要的决定/输入次数；失败时是否给出下一条可执行路标 |
| 披露 | L0 description tokens；loaded Skill/body；loaded tool schemas；无关 schema 比例 |
| 质量 | 任务完成率；Tool Search 首次命中率；补搜次数；误路由/缺工具次数 |
| 成本 | request/turn；uncached/cached/write/output tokens；provider-specific quota/cash；p50/p95 latency |

初期不锁死“cold ≤12 tools”之类数字。先用 Full/Native/Projected 三组在同一 golden journey 上比较；只有在
质量不下降、失败可解释的前提下，较窄披露才算优化。

明确停止以下做法：

- 不用 tool 调用频率直接生成权威 allowlist；
- 不把“未披露”当作授权或数据隔离；
- 不要求三 Hand 使用同名物理文件或同一种原生 API，但要求同名用户意图和同一 logical view；
- 不把 cached input 重复加到 input totals；
- 不对 provider 未知或 subscription meter 伪造人民币成本；
- 不因为旧设计曾有 6 个命令，就未经用户任务验证删除 4 个 Domain 前门。

## 11. 下一项设计决策

本调研支持一个修订既有编译设计的 ADR 和一个分阶段实施 brief，不支持新增“大一统交互层”：

1. **修订 ADR 0117 / agent-interface-compilation：统一 Disclosure Contract 是 InstallationPlan 的一等
   section。** 固化 N0–N3/H/A、installation/disclosure/auth 分离、logical-view parity、native/emulated/
   unsupported 规则；同时澄清 plan 与 render 的类型边界。
2. **Implementation brief：complete Distribution disclosure compilation。** 先补 Profile/Entrypoint refs，
   再补 plan/capability matrix，最后安装共享 lifecycle policy 的三只薄 adapter，并用同一 logical golden
   验收。

当前 topic 应视为**问题陈述成立，但终态要落进现有 Agent Profile + Distribution 编译链；成本基线和
客户端事实需保留证据等级，不能据此另立新 owner**。

## 12. 大迁移抽象复核：不新增第三层

这次判断不是从当前目录名反推出来的。关键迁移提交的意图连续且一致：

| 提交 | 迁移意图 |
|---|---|
| `4dbc1c66` | 冻结 Agent interface compilation 架构 |
| `041e4350` | 编译 System / Business Agent Profile |
| `e24a130f` | 引入事务性 Distribution v2 |
| `e6e542fc` | 把 entrypoint / lifecycle owner 迁入 Distribution |
| `f83cf8ab` | 让 Agent interface 经 Profile + Distribution 编译 |
| `619bc319` | 事务迁移旧 Claude interface |
| `2fed6cf9` / `f8d9d4a6` | 修复 package runtime contract 与 joined project identity |

与 canonical 搬迁表一起看，旧 `team/materialize/model/manifest.py` 明确被拆成
`AgentProfileSpec + Distribution ResolvedProfile/Plan`。因此本轮应做的是完成该拆分后的编译语义，不是
再发明一份替代它们的聚合 Manifest。

### 12.1 已有抽象足够承载终态

大迁移的 canonical design 已经给出了正确槽位：

```text
Team / Domain source
  ├─→ AgentProfileRelease
  └─→ Brain McpClientManifest
          │
          └─ Distribution resolve
               ├─ ResolvedProfile          # 已存在；target-neutral join
               └─ ResolvedEntrypoint       # 同阶段的小型 IR；Distribution 自有 source
                    ↓
                 plan(target policy)
                    ↓
               InstallationPlan            # target-specific、仍不含目标文件 bytes
                 ├─ selected profiles/content placement
                 ├─ MCP registrations + logical operation filters
                 ├─ disclosure views + composition rule
                 ├─ lifecycle bindings
                 ├─ native/emulated/unsupported conformance
                 └─ health/rollback intent
                    ↓
                 render
                    ↓
               RenderedTree → package → publish → apply/reconcile
```

这里唯一值得新增的是**既有阶段内部缺失的类型/字段**：`ResolvedEntrypoint`、InstallationPlan 的
`disclosure/lifecycle/conformance` section，以及 render 的明确输出类型。它们没有新的 source owner、没有
第三份业务输入、没有新的 runtime authority，因此不是“又加一层”。相反，把文件 bytes 从
InstallationPlan 移到 RenderedTree，才让 canonical `plan → render` 真正成立。

明确不增加：

- 不增加顶层 `disclosure/` 模块；
- 不增加与 AgentProfileRelease 并列的 DisclosureRelease；
- 不增加与 InstallationPlan 并列的 DisclosurePlan；
- 不让 Brain 读取 Profile 决定注册面；
- 不让 Distribution 读取 Team/Domain 源码补丢失语义。

### 12.2 统一行为的集合与状态机

三个当前端和未来端共享以下逻辑集合；这也是跨端 golden 应比较的对象：

```text
Installed   = target-applicable package capabilities
ProjectSet  = Installed ∩ current project squad
Advertised  = short(base entrypoints + ProjectSet profiles)
Disclosed   = base operations
            ∪ selected Profile requirements
            ∪ selected Entrypoint requirements
            ∪ explicit on-demand expansion
Executable  = Disclosed ∩ Brain auth/scope/approval result
```

`Advertised` 只含短导航，完整 Profile/Skill/Entrypoint 正文进入 `Disclosed` 的内容侧；Task/Card 的有界材料
继续由既有 `SessionEnvelope/ContextPack` 在执行时投影。WorkItem `tool_policy` 约束 shell/filesystem/network
执行环境，不能被误用为 MCP 披露或 Brain 授权。

因此“一致”有三个明确含义：

1. 同一输入状态产生相同 logical refs 和内容层级；
2. OC 控制的 L0 预算、选择/扩展/回收状态转换相同；
3. required 行为无法 native 实现时必须 emulated 或 fail closed。

它不要求 vendor 内核自带工具数、配置文件名、hook API 或原始 system prompt bytes 相等；这些差异由
Interaction Receipt 分项记录，不能混入 OC logical parity。

### 12.3 安装环节能解决什么、不能解决什么

Distribution 的安装/升级环节可以解决绝大部分物理差异：

- 生成目标原生 Agent/Skill/Profile/command 文件与极短 discovery metadata；
- 生成 Codex MCP allowlist、Hermes profile override、Claude lifecycle hook 等目标配置；
- 安装同一 target-neutral lifecycle policy 的薄 trigger adapter；
- 在目标原语不够时安装消费 InstallationPlan 的 OC filter/proxy；
- 把 emulation、health check、rollback 和 ownership 写入同一 plan/installed-state ledger；
- 对未来 Hand 只新增 target descriptor + renderer/runtime adapter，并复用全部上游 logical goldens。

安装环节不能解决、也不应越权解决：

- 上游 Release 没有携带的 Business operation requirements；
- Entrypoint 正文里没有结构化声明的 logical dependency；
- Brain manifest 缺失的 connector OperationRef → wire binding；
- Brain request-time auth/scope/approval；
- Task/Card 的有界业务材料选择。

前三项必须先在各自既有 owner 补齐，Distribution 才能确定性编译；后两项继续留在 Brain/Domain runtime。
这条边界既能让三端保持一致，也避免把 Distribution 变成第二个业务内核。

### 12.4 当前实现与终态的最短差距

| 迁移已提供 | 当前回归/空洞 | 终态修复位置 |
|---|---|---|
| Agent Profile `operations/resources` | Business operations 为空；short discovery 缺失 | Team logical connector refs → Business projector；Agent Profile identity 新字段 |
| Brain McpClientManifest stable mapping | connector 只有 server binding，缺 leaf operation mapping | Brain connector manifest/compiler |
| `ResolvedProfile.operations` | renderer 不消费 | Distribution planner |
| EntrypointSpec owner 已迁 Distribution | requirement 仍埋在 Markdown/wire name | Entrypoint schema + `ResolvedEntrypoint` |
| canonical `plan` 阶段 | current renderer 直接构造带 bytes 的 plan | `plan/` + RenderedTree 输出 |
| target capability descriptor | 五项过粗，emulation 不受约束 | `oc.target/2` disclosure/lifecycle capability matrix |
| hand-neutral squad policy 算法 | 被放在 CC 私有目录，另外两端缺 adapter | Distribution lifecycle policy + per-target adapters |
| transactional package/apply/rollback | 这一段结构和自检均已绿 | 保留，不重写 |

由此，最优雅的实施不是“大改一遍”，而是按上表逐项把迁移截断的语义接回既有编译链。package/apply
事务层无需重做；所有新测试应优先落在 logical join、plan conformance 和跨端 golden，而不是继续只测文件树。

### 12.5 三种实现路径的取舍

| 路径 | 短期代价 | 长期结果 | 判断 |
|---|---:|---|---|
| 只在 Codex renderer 生成 `enabled_tools` | 最低 | Business/Entrypoint requirements 仍缺；CC/Hermes 语义继续漂移；target `if` 增长 | 拒绝，最多可作一次性探针 |
| 新建 DisclosureRelease / DisclosurePlan / 顶层模块 | 高 | 复制 Profile requirements、Distribution plan 与 lifecycle owner；重建旧混合 Manifest | 拒绝 |
| 补齐上游 logical refs，恢复既有 plan/render 分界，安装薄 adapter | 中 | 一份逻辑契约、三种/未来多种物理产物；可 fail-closed、可 golden 对账 | 采用 |

这项选择的判断标准不是“改动文件最少”，而是终态里每个事实只有一个 owner、每次转换只有一个阶段、
每个端差异只出现一次。按这个标准，第三条是唯一不制造第二真相源的路径。

## 参考

- 旧设计：[`hand-oc-contact-surface.md`](../design/hand-oc-contact-surface.md)
- 迁移后 topic：[`agent-interaction-cost-progressive-disclosure-topic.md`](../briefs/agent-interaction-cost-progressive-disclosure-topic.md)
- 当前命令面：[`distribution/entrypoints/specs/`](../../distribution/entrypoints/specs/)
- Agent Profile release：[`agent-profile/.gen/release/catalog.json`](../../agent-profile/.gen/release/catalog.json)
- Brain wire fixture：[`mcp-wire-baseline.v1.json`](../../brain-mcp/tests/fixtures/mcp-wire-baseline.v1.json)
- [Claude Code MCP 官方文档](https://code.claude.com/docs/en/mcp)
- [Codex Skills 官方文档](https://developers.openai.com/codex/skills)
- [Codex MCP 官方文档](https://developers.openai.com/codex/mcp)
- [MCP tools 稳定规范](https://modelcontextprotocol.io/specification/2025-06-18/server/tools)

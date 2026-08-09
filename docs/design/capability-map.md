---
doc: design
title: "OC 能力地图 — 一人 AI 操作系统的能力面 · 落点 · 成熟度"
status: current
summary: "把 OC 当操作系统按能力面定义:感知/编排/组队/执行/记忆/进化/治理七格,每格钉到代码落点与成熟度;★感知+★组队是命门,其余框架也有;工具层 L3 分借用与自封装两族、共用同一 MCP 总线;三轴折中(复利/灵活/成本)的共同旋钮是 profile"
adrs: ["0009", "0016", "0021", "0034", "0044", "0050", "0060", "0098", "0099"]
last_reconciled: "2026-08-08"
---

# OC 能力地图(能力面 · 落点 · 成熟度)

> **本章是"能力镜头":把 OC 当一台操作系统,按它给创始人开放的能力面 + 资源边界来定义系统,并把每个能力钉到代码落点 + 标出成熟度。**
> 与 [`system-model.md`](system-model.md) 互补、不重复:那篇是**结构镜头**(脑/手/缝 + L1/L2/L3 能力栈、profile 拱心石);本篇是**能力镜头**(系统能做的所有事的外沿 + 现在做到哪)。两镜头看同一系统,别混。结构细节一律持指针引 system-model,不复述。

## 1. 重新定义:OS 管什么、边界由什么划

一个操作系统不由它的进程列表定义,而由它**给用户开放的能力面**和它**管理的资源边界**定义。

- **用户只有一个人(创始人)**;OC 要把这一个人放大成**一家公司**。所以它的能力边界 ≈ **"一家公司能做的所有事,减去招人"**。
- 划这条边界的轴:**可移植的自有核心(永不锁死)│ 可替换的外围(随时换)**。核心 = 脑/记忆/兵团的"身份";外围 = 执行引擎、垂直工具、触达世界的手 —— 后者全部可热插拔。**OC 持有的,只是让二者咬合的那道薄缝。**

## 2. 能力面(按世界信息流向 · ★ = 系统真正独特的能力)

> ★ 标记:**感知 + 组队** 才是"把一个人变一家公司"的命门;其余能力(编排/执行/记忆/进化/治理)别的 agent 框架也有。

```
  👤 创始人                                              📓 notebook(人↔脑界面)
   意图/上下文                                            notebook/ · SilverBullet
                          │
 ┌──────────────────────── 信息流向 ────────────────────────────────────────┐
 │  ★感知          编排            ★组队          执行           记忆          │
 │  SENSE  ───►  ORCHESTRATE ──► STAFF  ───►   ACT    ───►   REMEMBER        │
 │  世界/创始人    意图→拆卡       立队并管      够到并改世界    复利沉淀         │
 │  信号进来       →派活           按角色组织    经可换的手                      │
 │   │              │              │            │              ▲             │
 │ founder-       Hermes 看板    team/(44角色) bridge 占位     hermes-home/   │
 │ ambient/       (单编排真相源) roster.yaml   +人在CC执行     memories       │
 │ 信息交互A/B线  domains/execution →materialize 四层万能手     +中心 memory/  │
 │ +信息交互官    plan_commit     →profile物化  a-browser/win/cu              │
 │  (ADR 0044)   (单写者)        team-ops治理  跨机(位置常量) reflux 回流 ▲──┘
 │                               team-eval路由                (ADR 0021)      │
 │                                                       进化 EVOLVE          │
 │                                                  oc-revolution profile     │
 │                                                  +oc-self-evolution-weekly │
 │                                                  +/learn(只提案不自改)    │
 └───────────────────────────────────────────────────────────────────────────┘
 ══ 工具层 L3(★感知/执行 够到世界的装备 · 两族对称 · 共用同一 MCP 总线)═════════════
   借用:别人的 MCP tool(lark/playwright/抖音…)  ∪  ★自封装:自己的流程/逻辑→MCP(Dify 引擎)
        └──────────────► 触达世界:代码仓·网页·桌面·IM·支付·内容平台·信息流 ◄──────┘
 ══ 治理 GOVERN(横切全程)═════════════════════════════════════════════════════
   结构性隔离(手无 push/钱/prod 凭证)· 验证门(tests/CI)· persona 闸 brain-mcp/kernel/boundary thin:8930/orchestrator:8932
   安全分区 CORE(SG tailnet)⟂ EXPOSED(北京)只经 GitHub 单向 · CI as-code 一致性门
```

**读法**:从上往下是"创始人意图如何变成对世界的改变";中间那道"自有核心 / 可换外围"线是系统的真边界 —— 线上是 OC 永久持有、可带走的身份(脑/记忆/兵团),线下全部可替换。OC 自己写的代码只是缝合这条线的薄 glue。

## 3. 能力 → 落点(系统在哪实现)

| 能力 | 抽象 | 落点(目录/组件) | 关键机制 |
|---|---|---|---|
| **★感知** | 吸收创始人上下文 + 世界信号 | `founder-ambient/`(ambient.md + ambient-officer)· `external/mcp/{inbound,langbot,rsshub}` · `external/gateway/agentgateway` | 数字孪生**只记录不判断**;A 线入站(信息交互官独占)/ B 线出站枢纽(N×M→N+M);见 [`info-interaction.md`](info-interaction.md),ADR 0044 |
| **编排** | 意图→拆解→派活→交付,一脑 N 项目 | Hermes **看板**(单一编排真相源)· `brain-mcp/domains/execution/plan_tools.py`(`plan_request`→`team_commit`)· dispatcher 扫板 | 卡 4 源头 → 同一 source-agnostic 后端;大脑是 board 唯一写者。见 [`execution-model.md`](execution-model.md)、[`card-sources.md`](card-sources.md) |
| **★组队** | 立起并管全生命周期的专家兵团 | `team/core/roster.yaml`(**44 角色**)+ `team/core/catalog.yaml`(**122 条能力**,ADR 0099 从 team 搬出)· `team/materialize`(model→compile→install)· `team/team-ops` · `team/eval` | **profile = 拱心石**(description=路由面 / hand=引擎 / skills=装备);声明一处 → 物化成 Hermes profile + 项目感知投影。见 [`team-paradigm.md`](team-paradigm.md)、[`team-roster.md`](team-roster.md) |
| **执行** | 够到并改变世界,引擎可换、跨机 | `brain-mcp/offline/dispatch/bridge.py`(占位 worker + 人在 CC 执行 = 2.b)· `external/cli/{cc,codex}` · 四层手 `a-browser/a-win/a-cu` | `hand=none`→脑自跑;`hand≠none`→bridge;Ubuntu 设计 + Windows 执行。⚠️「git 当总线」已随 ADR 0098 退役 —— 上下文中心化后位置是常量。见 [`platform-projection.md`](platform-projection.md)、[`l2-platforms.md`](l2-platforms.md) |
| **记忆** | 把学到的复利沉淀成可移植资产 | `hermes-home/memories`(MEMORY/USER 全局,上游原生不碰)· **`hermes-home/memory/`(中心 Memory 空间,tier1 单期 + tier3 长期,ADR 0098)**· `notebook/` | 两层记忆(全局跟人走 / 项目按 `project.members` 判可见);reflux 把手学到的回流进脑。见 [`memory-plane.md`](memory-plane.md)、[`learning-loop.md`](learning-loop.md),ADR 0021/0098 |
| **进化** | 改进技能/团队/自身架构 | `oc-revolution` profile · `workflows/oc-self-evolution-weekly.yaml`(cron)· `/learn` skill | **只提案不自改**;reflux promote 把候选搬进资源中心。见 [`learning-lines.md`](learning-lines.md) |
| **治理** | 不锁死 + 分区 + 验证当门 | **无风险审批门**(7 硬门已于 2026-07-28 整体拆除)· 结构性隔离(手无 push/钱/prod 凭证)· 验证门(tests/CI/健康检查)· `brain-mcp/kernel/boundary/` 持 persona/surface/scope/egress 四道闸 · CORE⟂EXPOSED 安全分区 · CI `validate-*.py` | 保护靠机制不靠自觉;**一个组件只准活一个信任区**(no-straddle,北京 Dify 即此例,见 [`dify-integration.md`](dify-integration.md)),ADR 0050(分区)|

### 3.5 工具层(L3)的两族:借用 vs 自封装 —— 都经同一个 MCP 边界

执行/感知够到的"垂直工具"(L3)不是一种,而是**两族,按来源对称**;无论哪族,进 OC 的接口都是**同一个 MCP 边界**(统一总闸、统一收窄、统一可换):

| | **借用 L3**(用别人的能力) | **自封装 L3**(把自己的能力发布成 MCP) |
|---|---|---|
| 是什么 | 别人现成的 MCP tool | 自己的**自定义 agent 流程 + 固定逻辑** |
| 例 | `lark` / `playwright` / `抖音` / `小红书` / `posthog` … | idea-factory 的因子流、自定义多步 LLM 流、确定性服务逻辑 |
| 引擎/落点 | `external/mcp/*`(挂 profile) | **Dify = 自封装引擎**(可视化编排 LLM 流 → publish 成 MCP 叶子);纯确定性逻辑也可直接写成 MCP server(如 `brain-mcp` 本身) |
| 合 glue-only? | 借而不造 ✅ | Dify 本身是借来的开源**车间**;在里面**封装的是你自己的能力**——不是造轮子,是声明式编排 + 经 MCP 暴露 ✅ |

> **关键对称**:OC 的工具层 = **借来的 + 自封的**,两族共用一条 MCP 总线。所以"借而不造"不等于"只能用别人现成工具" —— 你能把**自己独有的 agent 流程/固定逻辑**封成 MCP 叶子,与借来的工具在同一层、同一接口被手/卡调用。**Dify 就是这一族的封装引擎(不是编排器,见 [`dify-integration.md`](dify-integration.md) 红线)。** 北京公网 Dify 只是它的**首个部署实例**(暴露区),不等于这个能力本身。

## 4. 三轴折中:复利 / 灵活 / 成本

系统不是只在"放大↔不锁死"二维上权衡 —— **成本是可独立旋的第三个旋钮**,且有明确落点。

```
                    复利 COMPOUND(放大)
                   记忆累积 · 队越用越强 · 自进化
                          ╱╲
                         ╱  ╲
                        ╱ OC ╲      ← 每个能力域都在这三者间取一个点
                       ╱ 缝合 ╲
                      ╱________╲
        灵活 FLEX            成本 COST
     脑/手/工具可换         便宜可换的脑 · per-role 选模型 · 免费通道
```

| 轴 | 系统能折中什么 | 可旋的旋钮(落点) |
|---|---|---|
| **复利** | 学到的东西累积、可带走 | 两层记忆 + reflux 回流 + oc-revolution 自进化 |
| **灵活** | 不被任何技术锁死 | `roster.hand` 改一行换执行引擎;`mcp/plugins` 即插即用换工具;脑是自有 fork,核心永远可带走 |
| **成本** | 算力/订阅花多少 | `external/router/cli-proxy-api` 换便宜 LLM(腾讯 LKEAP / tc-code)· **profile.model 轴** per-role 选模型(便宜角色用便宜默认)· hand 选订阅 PTY(省)vs `claude -p` 计量池(烧钱)· **no_agent cron**(零 LLM 零 token)· **免费通道**(飞书通知/审批零 LLM)· **借而不造**(不自研=省开发) |

> **三轴的共同旋钮 = `profile`。** 它同时持有 `description`(复利:路由质量)、`hand`(灵活:换引擎)、`model`(成本:换模型)三个轴 —— 这正是 profile 当第一公民的原因(展开见 [`system-model.md`](system-model.md) §脊柱)。

## 5. 成熟度快照(2026-06-27)

> 🟢 LIVE = 跑通/已验证 · 🟡 在建 = 部分 live 或脚手架已立 · 🔵 设计闭合未验证 = 文档定稿、未跑。
> ⚠️ 本节是**会过时的快照**,与代码漂移即更新并改上面的 `last_reconciled`。

| 能力 | 落点 | 状态 | 依据 |
|---|---|---|---|
| **★感知** | founder-ambient(数字孪生) | 🟢 LIVE | install+挂载+e2e(AMB01/02)全绿;Phase2 自动采集 deferred |
| | info A 线入站(langbot/rsshub) | 🔵 设计闭合 | scaffold 已立、原生飞书 adapter 存在但没启 |
| | info B 线枢纽(agentgateway) | 🟡 灰度部署 | lark+playwright 经网关 live(ADR 0060);CC 手 MCP 供给层已建(install-team 5d);余量=stdio 供给决策 + 凭证类 http 迁移 |
| | 信息交互官 profile | 🔵 设计闭合 | charter 定稿,未物化绑定 |
| **编排** | 看板/plan_commit/dispatcher/卡4源头 | 🟢 LIVE | 全链路 e2e 验证,日常主路 |
| **★组队** | roster 44 角色 + team-ops + eval | 🟢 LIVE | v2 meta-model(ADR 0034)已 deploy,组级继承验过 |
| | gen-profiles/install-team | 🟢 LIVE | 物化到 Hermes profile 跑通 |
| | materialize 编译器(新重组) | 🟡 在建 | resource-model/kind 收敛重组执行中 |
| | 项目感知投影(project cc --apply) | 🟡 在建 | 基础 live,首例 ruthless-vc(project:idea-factory) |
| **执行** | bridge 2.b(占位+人在 CC 执行) | 🟢 LIVE | OC 核心价值,e2e 闭环验证 |
| | CC 手 / 跨机 git 总线 | 🟢 LIVE | 现行第一手 + Ubuntu↔Windows 实测 |
| | Codex 第二手 | 🟡 在建 | MCP 枚举 9 意图已验,真 work-loop 领卡待验,hands.yaml=DRAFT |
| | 四层万能手 a-browser/win/cu | 🟢 LIVE | 三个全 ✓Connected;个别功能(截图)验证待办 |
| **记忆** | 全局 memories + notebook | 🟢 LIVE | MEMORY/USER 落地 + 备份 cron 跑通 |
| | 项目 memory.md(reflux 落点) | 🟡 在建 | 落点存在,靠 reflux 喂养 |
| | **reflux v2 回流** | 🔵 **未验证** | **承重墙缺口**:设计闭合、运行未证实(ADR 0021) |
| **进化** | oc-revolution + self-evolution-weekly | 🟢 LIVE | 端到端实测(扫板 + 路由 CC + 飞书通知) |
| | /learn | 🟢 LIVE | Line A 零基建即用 |
| | reflux promote(候选→正式) | 🔵 未验证 | 依赖 reflux 回流 |
| **治理** | 结构性隔离 + 验证门 + persona 闸 + CI 一致性 | 🟢 LIVE | 7 硬门已拆(2026-07-28);现存保护均为机制性,不靠手自觉 |
| | 安全分区 CORE⟂EXPOSED | 🟡 在建 | CORE(SG)锁定 done;北京 EXPOSED 接入 pending |
| **成本** | router / model 轴 / no_agent / 免费通道 | 🟢 LIVE | 全部旋钮可用 |
| **工具层 L3** | 借用 L3(别人的 MCP tool) | 🟡 在建 | lark/playwright/inbound 等已接,蒙文/中国平台多为占位待接(见 §3.5) |
| **☆ 自封装 L3** | 自定义能力→MCP(Dify 封装引擎) | 🔵 设计 | 把自己的 agent 流程/固定逻辑发布成 MCP 叶子;Dify 实例架构定稿未实现(`vendor/dify` 待加,北京公网为首个部署),见 [`dify-integration.md`](dify-integration.md) |

### 完成度真相(一眼读)

```
编排   ████████████████████ ~100%  🟢 最成熟,纯骑原生
成本   ████████████████████ ~100%  🟢 旋钮全 live
★组队  ███████████████░░░░░  ~75%  🟢核心强 / 🟡重组+投影在建   ← 命门之一,基本盘扎实
执行   ████████████████░░░░  ~80%  🟢CC手 / 🟡Codex+多手补全
治理   ████████████████░░░░  ~80%  🟢结构性隔离+验证门 / 🟡北京分区
进化   ██████████████░░░░░░  ~70%  🟢自进化跑通 / 🔵promote 卡在 reflux
记忆   ████████████░░░░░░░░  ~60%  🟢存储 / 🔵reflux 回流未证实   ← 承重墙
工具层 ███████████░░░░░░░░░  ~55%  🟡借用L3部分接 / 🔵自封装L3(Dify)纯设计
★感知  ████████░░░░░░░░░░░░  ~40%  🟢创始人侧 / 🔵世界信息流侧全是设计  ← 命门之一,最空
```

**三条最值得盯的结论:**

1. **两个命门成熟度恰好相反**:**组队★** 是全系统最扎实的独特能力(基本盘 live);**感知★** 最空 —— 创始人侧(数字孪生)live,世界信息流侧(IM 入站/信息枢纽/信息交互官)全是设计闭合未跑。感知是当前回报最高的下钻方向。
2. **唯一"承重墙级"风险 = reflux 回流(🔵 未验证)**:它同时卡住**记忆复利**和**进化 promote**。设计反复称它是"2.b 价值路线的配套承重墙",但运行从未证实 —— 把"用了手 + 又不丢学习"闭合的单点缺口。
3. **绿的部分有共性**:凡**骑原生 Hermes**(编排/dispatcher/看板)或**确定性无 LLM**(成本旋钮/结构性隔离/CI)的全 🟢;凡 **OC 自加的高阶闭环**(reflux/信息交互/Codex 多手)越往"自进化稳态"走越偏 🔵。印证 glue-only 的代价分布:**借来的成熟、缝出来的还在证。**

## 关联
- [`system-model.md`](system-model.md):结构镜头(脑/手/缝 + L1/L2/L3 + profile 拱心石)——本章的姊妹镜头。
- [`info-interaction.md`](info-interaction.md):感知★ 世界信息流侧的完整设计(当前最空的能力域)。
- [`learning-loop.md`](learning-loop.md):reflux 承重墙(当前唯一承重墙级风险)。
- [`dify-integration.md`](dify-integration.md):自封装 L3 的封装引擎(Dify=自定义流程→MCP,非编排器)+ no-straddle 双实例。

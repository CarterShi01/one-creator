---
doc: reference
title: "Super Team 版图 — 一人公司全景(L0–L6 · 权威整合版)"
status: current
summary: "一人公司全景(L0–L6 · 权威整合版)"
last_reconciled: "2026-07-03"
---

> 📌 **活参考(非现状权威)。** 仍在用的菜单 / 仍成立的机制参考;系统**现状**以 [`design/`](design/) 为准,历史调研在 [`research/`](research/)。

# Super Team 版图 — 一人公司全景(L0–L6 · 权威整合版)

<!-- layers × roles × skills × hands(7类执行载体)× 治理 -->


> 一张图看清从创始人到执行的整支团队:**4 轴正交骨架 + L0–L6 顶到底视图 + 角色/技能/手/治理各层落地**。
> 本文是**顶层全景 + 各层落地**的整合;真相源在别处,本文引用不重复:
> 角色全景 `team/TEAM.md`(生成)· 角色定义 `team/profiles/<role>/` · 治理细节 [`hitl-governance.md`](hitl-governance.md) · 手的隔离机制 [`workmode-pattern.md`](workmode-pattern.md) · 正交轴 [`orthogonal-layers-and-orchestration.md`](orthogonal-layers-and-orchestration.md) · 调研出处 [`team-references.md`](team-references.md)。

---

## 0. 骨架:4 轴正交 + 嫁接铁律
```
Hermes 实例(永远 1 个,常驻 OS)
 ├ workspace(项目轴)= repo/terminal.cwd        每项目 1
 ├ profile(角色轴)  = 身份+记忆+skill+tool+凭证+model   每角色 1 套(per-profile 独立)
 └ Kanban(协作轴)   = 跨角色任务依赖 DAG        每项目 1 板
   CLAUDE.md/roadmap = 项目上下文(不是轴)
```
**嫁接铁律**:方法论 → **skill(上 profile)** · 执行 → **hand(上 workspace)** · 编排 → **Kanban** · 经营 → **人**。
**自动化 = 验证门(L6 治理),不只是 profile;merge / 花钱 / 对外 / 删数据 = 永久人工。**

---

## 1. L0–L6 顶到底全景图
```
L0  创始人(人/CEO)        方向 · 拍板 · 验收 · 7 类硬门最终 YES
        │ goal ↓                                              ▲ 高危/待信任动作上交
L1  Hermes 实例(1,常驻 OS)  托管所有 profile/看板/手;一个脑,不为项目重启
        │
L2  编排 + 协作            cto(orchestrator profile,只路由不执行) ⇄ Kanban(任务依赖 DAG)
        │ 按 routing.md 派卡(任务信号→角色)↓
L3  角色层(23 profiles,按 division)  每个=身份 SOUL + autonomy 类 + 选哪个引擎(roster.yaml hand)
        │ 按 Delegation Contract 委派任务 brief 给手(team/HANDS.md)↓
L4  执行手层(两类,标准见 team/HANDS.md)
   ├ L4a Agent hand(自带脑)= Engine × Role-profile:每角色一个 CC(Model B,~17 身份);引擎注册表 team/hands.yaml,Codex/未来 X 加一条即接
   └ L4b Tool hand(无脑端点,MCP/CLI):playwright · lark · gh · n8n ·〔媒体 MCP:另 session〕
        │ 每个动作落地前过 ↓
L6  治理控制面(横切!不在底部) ── 矩阵裁决[角色autonomy × 动作风险] → 自动放 / 验证门 / 人工门
        │ 自动放 or 验证门绿 ↓                                  └ 高危/待信任 → greenlight Inbox → 回 L0
L5  工作介质               monge-ai repo + worktrees(/workspace)+ notebook
```
> **关键:L6 是横切的控制面,不是最底层。** 每个 L4 动作要落进 L5 之前,先过 L6 的"角色×风险"裁决;低危自动、中危看验证门、高危回 L0。

## 2. 逐层速查
| 层 | 是什么 | 轴 | 数量 |
|---|---|---|---|
| L0 创始人 | 人:方向/终审/不可逆动作 | 经营留人 | 1(你) |
| L1 Hermes 实例 | 常驻脑/OS | 底座 | **永远 1** |
| L2 cto + Kanban | 路由 + 任务 DAG | 协作轴 | cto 1 · 每项目 1 板 |
| L3 角色 = profile | 身份+skill+config+凭证+autonomy | 角色轴 | 每角色 1 套 |
| L4a Agent hand | 自带脑的手 = Engine × Role-profile(每 profile 一个 CC,Model B) | 执行轴 | 每角色 1 个 agent hand;引擎注册表 hands.yaml |
| L4b Tool hand | 无脑 MCP/CLI 端点,跨角色共享 | 执行轴 | 按需(playwright/lark/gh/n8n…) |
| L5 workspace | repo/worktree/notebook | 项目轴 | 每项目 1 |
| L6 治理控制面 | 角色×风险 裁决矩阵 + 棘轮 + 7 硬门 | 横切(自动化) | — |

---

## 3. L3 角色层(23 agent / 11 division + 3 human · 详见 team/TEAM.md)
- **leadership**:cto(只路由)· chief-of-staff
- **engineering**:architect · dev · frontend · qa · security · code-reviewer · devops
- **product/design/data/domain**:pm · designer · data · **mongolist**
- **gtm-marketing**:market-researcher · content-writer · seo · social-media · growth · marketing-lead
- **gtm-sales/ops/strategy**:sales · finance · support · researcher
- **👤 human-only**:founder-ceo · legal · accounting(见 `team/profiles/_HUMAN.md`)
- tier:core 8 / optional 15 · autonomy(L6 维度 A 真相源):autonomous 13 / hitl-assistant 10。

---

## 4. L4 执行手层(两类:L4a Agent hand + L4b Tool hand · 标准见 [`team/HANDS.md`](../team/HANDS.md))
**L4 有两类手,别混**(完整标准见 `team/HANDS.md`):
- **L4a Agent hand(自带脑)** = **Engine × Role-profile**——CC/Codex/未来 X 这类自带 LLM 脑的工具,**委派一个任务**(它自己多步推理后交付)。引擎由 [`team/hands.yaml`](../team/hands.yaml) 注册;**加未来 agentic 工具 = 加一条 descriptor**,系统其余 engine-agnostic。
- **L4b Tool hand(无脑端点)** = MCP/CLI 能力端点,**按动作调用**(playwright/lark/gh/n8n/媒体 MCP…)。
- **L3→L4a 走统一 Delegation Contract**:`brief(goal/验收/workdir/身份/approval)→ choose-engine 选引擎 → 按 descriptor 的 invoke dispatch(本地/跨机)→ 结构化 result 回执 → 全程过 L6`。

### 4.1 · L4a — Agent hand:每 profile 各驱"它自己的"CC(Model B,= engine=claude-code 的特例)
- **per-role CC profile = Agent hand 在 engine=claude-code 时的实例**;换/加引擎(Codex…)不特事特办,走 `hands.yaml`。当前 ~17 种 CC 身份的配置真相源 = [`team/plugins.yaml`](../team/plugins.yaml)。
- **每个角色一个属于自己的 CC**:`CLAUDE_CONFIG_DIR → profiles/<role>/claude-code`,装该角色的插件包(`team/plugins.yaml`)。**编码 / PPT / 视频脚本 / 文档 / 调研 全委托给它那只 CC**——CC 在这些领域够专业,不另接。
- **凭证共享**:各 CC 的 `.credentials.json` softlink → 一份 Max OAuth(一次登录,全角色用)。
- **profile : CC 默认 1:1(推荐),但不锁死**:`CLAUDE_CONFIG_DIR` 只是环境变量,一个 profile 想驱第二套 CC 配置可显式调 `claude.real` 指另一目录;但通常**用"一个 CC 装满 skill"代替**,不为多能力把角色切碎。
- ⚠️ **别把这层叫 "workmode"**:业界 "mode" 指 plan/build/review(= CC 的 6 个 permission mode:default/acceptEdits/plan/auto/dontAsk/bypassPermissions);**这层(一手 N 份 per-role 配置隔离)业界叫 "per-role CC profile"**。机制(HOME①/config-var-shim②/XDG③ + 凭证 share/isolate)详见 [`workmode-pattern.md`](workmode-pattern.md)。

### 4.2 · L4b — Tool hand 按 7 类执行载体补 CC(L4a)够不到的
**CC 的本质 = 能在终端/仓库里靠"写代码 + 写文本 + 敲命令"完成的事**。下表 B–F 的专家手即 **L4b Tool hand**(G 是人):这一类很宽,但创业公司的执行面有整整四五片不在这类里(别的模态 / 对外副作用 / 常驻事件 / 业务系统 / 人的判断)。按"动作的本质"分,执行载体共 7 类,**CC 只占第 A 类(+ B/E 里"写代码生成"那一半)**:

| 类 | 要执行什么 | CC? | 专家手(CC 干不了的) |
|---|---|---|---|
| **A 造物/著述** | 写代码、文档、spec、计划、分析、基础 PPT、github | ✅ **CC 主场,全委托** | — |
| **B 生成非文本媒介** | 图像、视频、配音/音乐、设计稿 | ❌ 不同模态/GPU runtime | image-gen(FLUX/ComfyUI)· 视频(Manim/Remotion/剪辑)· 配音(ElevenLabs/TTS)· 设计(Figma/Canva) |
| **C 对外发生副作用** | 发邮件/IM/短信、发社媒、收款、签约、改 CRM | ❌ 触达不了外部系统(要 API),且多是 HITL 硬门 | 邮件(Gmail/Resend)· IM(Slack/**Lark✅**)· 短信电话(Twilio)· 收款(**Stripe**)· 签约(DocuSign)· 社媒发布(Buffer/小红书) |
| **D 常驻/事件驱动** | webhook、定时、监控告警、把 A 系统事件接到 B 系统 | ❌ CC 请求驱动+短命,不常驻 | **n8n/Zapier/Make(集成总线)**· Hermes cron · 监控(Sentry/uptime/Grafana) |
| **E 操作业务系统(SoR)** | CRM、会计、分析、项目管理、在线文档/表格、DB 运维 | ❌ 状态活在 SaaS 里,文件系统够不着 | Notion/Sheets/Airtable · 分析(GA/**PostHog**)· 会计(Xero/QuickBooks)· DB-MCP(Postgres/Supabase)· CRM(HubSpot/Attio) |
| **F 领域核心 runtime** | 传统蒙文整形/竖排 · ASR/TTS/MT(泛化=任何 ML/视觉/音频/硬件核心) | ❌ | **Mongolian-MCP · ASR/TTS · 汉蒙 MT** |
| **G 人的判断** | 法务、财务终审、品牌、定价、招聘、方向 | ❌ 不是工具 | **L0 创始人 / human-only(legal/accounting)** |

> **心智图**:CC = 造物手(maker)。创业公司还需要 **行动手(actor,对外副作用)· 常驻手(automation,事件总线+监控)· 媒介手(media)· 领域手(domain)· 人(human)**。CC 是一个象限,不是整张图。

### 4.3 · L4b 接手 roadmap(需要 ≠ 现在接;solo + pre-revenue,90% 现在接是负债)
| 阶段 | 接什么 | 类 | 为什么这个时点 |
|---|---|---|---|
| **已有** | Playwright(浏览器)· Lark(IM/文档/日历) | C/D | 已接 |
| **现在(产品命脉)** | **ASR/TTS · Mongolian-MCP · 汉蒙 MT** | F+B | Phase-1 闭环"语音→传统蒙文→竖排图"里 CC 碰不了的部分;既是产品 provider(dev 集成),也挂 MCP 让 qa/mongolist 直接测"是不是传统蒙文" |
| **紧接着(杠杆最高通用手)** | **n8n/Zapier(事件集成总线)** · 一有用户加 **PostHog** | D/E | 创业大量"胶水执行"是事件驱动的(Stripe 来单→建 CRM→通知群),CC 结构上做不了常驻事件;**除蒙语外最该现在上的非 CC 手** |
| **有营收/用户再接** | Stripe(收款=花钱硬门)· 邮件营销(Resend)· CRM(有线索)· Sentry(进生产)· 社媒调度/广告(投放期)· 会计(有流水)· 视频/图像(内容期) | C/D/E/B | 没数据/客户/营收去喂之前,接了是负债 |

> 命中 C/D/E 里的对外发送/花钱/删数据,一律走 L6 七类硬门(见 §6.2)。

### 4.4 · L4a 隔离机制(per-role config 定位 = hands.yaml 的 `config_dir_env`)
| 模式 | 何时 | 例 |
|---|---|---|
| **②config-var-shim**(指 per-profile) | 手有专属 config-dir 变量 | CC=`CLAUDE_CONFIG_DIR`、Codex=`CODEX_HOME` |
| **①HOME**(免费,已 per-profile) | 手写 `$HOME/.xxx` | 多数小 CLI |
| **MCP-per-profile**(config.yaml) | 非 CLI 的 MCP 手 | playwright · lark · Mongolian-MCP · ASR/TTS |
| **SaaS-account-as-config**(env 选账号) | 云手无本地文件 | image-gen API · ASR/TTS API · 社媒 cookie |
凭证:**共享**(softlink 一份,CC 现做法)vs **独立**(各角色各账号)——是选择不是限制。

---

## 5. SKILL 层(方法论+领域,装 profile;SKILL.md 开放标准)
**核心套件(每个 worker 都装)**:`brainstorming`·`writing-plans`+`executing-plans`·`verification-before-completion`·`requesting/receiving-code-review`·`using-git-worktrees`(obra/superpowers 221k★)。脑:`kanban-orchestrator`(cto)/`kanban-worker`(worker)。
**角色→skill(权威源)**:工程吃 superpowers + Hermes software-development;**业务角色用 anthropics/knowledge-work-plugins**(pm/finance/sales/support/data/marketing 各有现成 plugin);gtm 用 **coreyhaines31/marketingskills(32.5k★)+ seo-geo-claude-skills**;研究用 deep-research+arxiv。完整 role→skill 表见本文历史版/调研(team-references)。
**GAP 自建**:① mongolist `encoding-review`(Unicode 整形/FVS-MVS + mongol_code/HuffmanTranslit/r12a 黄金集,编码回归 block)· ② social-media-cn(从 agency-agents-zh 起底稿)· ③ devops deploy-`<平台>`。
⚠️ 业务 skill 不共享记忆:顺序交接把上游产出粘进下游 prompt 或走看板卡。

---

## 6. L6 治理控制面(细化 · 详见 hitl-governance.md)
**自治不是开关,是「角色自治类 × 动作风险档」矩阵的交点裁决,且是棘轮(从全手动起、按证据单调放宽)。**

### 6.1 裁决矩阵
| | 低危/可逆(读/查/起草/跑测试) | 中危(改文件/装依赖/draft PR) | 高危/不可逆(7 硬门) |
|---|---|---|---|
| **autonomous 角色**(产出可自动验证) | ✅ 自动放 | **验证门**(tests/CI/critic 绿→自动放,否则 block) | 🔴 永久人工 |
| **hitl-assistant 角色**(主观/对外) | ✅ 起草自动 | 草稿 + 人工 | 🔴 永久人工 |
- 维度 A 角色自治类 = `team/core/roster.yaml` 的 `autonomy`(真相源)。维度 B 动作风险档 = 策略判定。

### 6.2 7 类永久硬门(任何角色任何阶段都不自动)
merge/push 主干 · 删数据 · 花钱 · 对外发送 · 改凭证 · 法务/民族语言内容 · 改正在跑的栈。
落地 = 每 profile `approvals.greenlightRequiredFor: [merge,push,destructive,spend,external-send,credential-change,stack-change]` → 命中进 greenlight Inbox 等创始人 YES。

### 6.3 棘轮(start conservative → widen on evidence)
全员从 L0(`approvals.mode: manual`)起;autonomous 角色的"中危自动放行包络"随**验证轨迹**(连续 N 卡 tests/CI/critic 绿、零回归、零越界)逐张放宽。hitl-assistant 不随时间扩到对外/不可逆(身份决定)。**7 硬门永不并入棘轮**(不可逆动作验证门实测 17% 漏报)。

### 6.4 怎么落地 + 和各层关系
- **真相源**:`roster.yaml` autonomy(L3)。**PDP**:每 profile `config.yaml approvals`(`mode: manual→smart` + `greenlightRequiredFor`)。**验证门**:qa/security/mongolist/code-reviewer 角色(L3)+ tests/CI/critic(自动)。**监控+介入**:Kanban(L2)浮 blocked/greenlight 给创始人。
- **关系**:L6 用 **L3 角色的 autonomy 类 × L4 动作的风险档** → 裁决该动作能否进 **L5**,高危/待信任上交 **L0**。验证门本身一部分就是 L3 的 qa/security/mongolist 角色。
- **爬棘轮 L0→L4**:L0 全手动 → L1 测试绿自动进 review → L2 `approvals.mode: smart` → L3 加 critic worker → L4 cron 夜间派低危卡。
> Hermes 无原生 trust-ratchet;棘轮 = 本矩阵 + `approvals.mode: smart` + 人工周期复盘(看板看每角色成功率/回归/越界)拼出来。

> **⚙️ 终态实现(ADR 0016,2026-06):不建自研治理引擎,机制融合进原生 CC permission(`install-team.sh` projector 生成)。**
> 自研 `governance_check` 已退役;大脑侧 = 原生 `approvals.mode`(执行已外包,基本 moot)。
> **⚠️ 当前策略 = 全放宽 `bypassPermissions`(创始人决定,零摩擦):7 门 CC 硬强制 OFF,安全靠 ① 结构性(手无 push/钱/prod 凭证)② SOUL 7 门软指令 ③ 撞门 `kanban_block`。** 收紧 = 改 projector PERM 为 `acceptEdits`+deny 重跑。详见 `hitl-governance.md` 顶部状态条。

---

## 7. 落地优先级(roadmap)
- **现在**:核心套件 superpowers 装上各 CC;给 core profile 配 7 硬门 `greenlightRequiredFor`;**接 3 个产品手:ASR/TTS · Mongolian MCP · 汉蒙 MT**(§4.3);开建 mongolist `encoding-review`。
- **紧接着**:接 **n8n/Zapier 事件集成总线**(除蒙语外杠杆最高的非 CC 通用手);一有用户加 PostHog。business plugins 按角色装;autonomous core 切 `approvals.mode: smart`(L2);建周期复盘棘轮。
- **扩规模(营收/用户拉动)**:Stripe(花钱硬门)/邮件/CRM/Sentry/image-gen/视频/CN 社媒(HITL)、critic worker(L3)、cron(L4)——见 §4.3 阶段表。
- **始终**:方法论上 profile、执行上 workspace、编排走 Kanban、经营留人;7 硬门永久人工。

## 附:源
正交轴 `orthogonal-layers-and-orchestration.md` · 治理 `hitl-governance.md` · 手隔离 `workmode-pattern.md` · 角色 `team/`(roster.yaml/TEAM.md/profiles) · 调研出处与 stars/license `team-references.md`(superpowers/anthropics-skills/knowledge-work/coreyhaines31/seo-geo · playwright-mcp/lark/codex/mongol_code/HarfBuzz/manim-mcp/xiaohongshu-mcp 等)。CC 的 6 permission modes 与 CLAUDE_CONFIG_DIR 多配置:Claude Code 官方文档。

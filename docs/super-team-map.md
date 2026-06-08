# Super Team 版图 — 一人公司全景(L0–L6 · 权威整合版)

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
L3  角色层(23 profiles,按 division)  每个=身份 SOUL + skills + 自己 config + 凭证 + autonomy 类
        │ 每角色(除 cto)各驱"它自己的"执行手 ↓
L4  执行手层               ① 每 profile 一个 CC(Model B,装满该角色 skill,啥都委托它)
                          ② 共享专家手(MCP/API):playwright · lark · ASR/TTS/MT · Mongolian-MCP · image-gen …
        │ 动作落地前,每个动作过 ↓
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
| L4 手 = CC + 专家手 | 每 profile 一个 CC(B)+ 共享 MCP/API 专家手 | 执行轴 | 每角色 1 CC(默认);专家手按需 |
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

## 4. L4 执行手层

### 4.1 Model B:每 profile 各驱"它自己的"CC(CC 当万能手)
- **每个角色一个属于自己的 CC**:`CLAUDE_CONFIG_DIR → profiles/<role>/claude-code`,装该角色的 skill。**编码 / PPT / 视频脚本 / 文档 / 调研 全委托给它那只 CC**——CC 在这些领域够专业,不另接。
- **凭证共享**:各 CC 的 `.credentials.json` softlink → 一份 Max OAuth(一次登录,全角色用)。
- **profile : CC 默认 1:1(推荐),但不锁死**:`CLAUDE_CONFIG_DIR` 只是环境变量,一个 profile 想驱第二套 CC 配置可显式调 `claude.real` 指另一目录;但通常**用"一个 CC 装满 skill"代替**,不为多能力把角色切碎。
- ⚠️ **别把这层叫 "workmode"**:业界 "mode" 指 plan/build/review(= CC 的 6 个 permission mode:default/acceptEdits/plan/auto/dontAsk/bypassPermissions);**这层(一手 N 份 per-role 配置隔离)业界叫 "per-role CC profile"**。机制(HOME①/config-var-shim②/XDG③ + 凭证 share/isolate)详见 [`workmode-pattern.md`](workmode-pattern.md)。

### 4.2 CC 干不了/不专业 → 专家手(现在该接的 TOP)
CC **够用**(继续全委托):编码/repo/shell/文件、写作(文档/spec/计划/文案/调研)、分析、基础 PPT、github。
CC **根本做不了 → 必须专家手**:
| # | 手 | 为什么 CC 不行 | 工具 | 接法 | 现在? |
|---|---|---|---|---|---|
| 1 | **ASR/TTS 语音手** | CC 不能处理音频;"说蒙语↔出蒙文/朗读"是产品命脉 | 多供应商 API(核实输出传统蒙文) | skill 驱 API / MCP | **⭐现在** |
| 2 | **Mongolian MCP(整形+竖排渲染)** | CC 不能做 HarfBuzz/Pango 竖排整形+FVS/MVS+Menksoft 互转;**护城河** | 自建:mongol_code + hb-shape + Pango;HuffmanTranslit 自写 | stdio MCP(mongolist) | **⭐现在** |
| 3 | **汉→传统蒙文 MT 手** | 通用 LLM 译传统蒙文不稳,需垂直供应商 | 垂直 MT API | skill 驱 API | **⭐现在** |
| 4 | image-gen 手 | CC 不能生成图像(祝福图) | FLUX/ComfyUI/SD API | API/MCP | 内容期 |
| 5 | CN 社媒发布手 | CC 不能操作小红书/抖音真实会话 | xiaohongshu-mcp(cookie) | MCP **+ HITL 门** | GTM 期 |
| 6 | 视频渲染手 | CC 能写脚本,但渲染要 ffmpeg/GPU runtime | manim-mcp / Remotion | MCP/CLI | 内容期 |
| ✅ | playwright(浏览器) · lark(IM/文档) | CC 不能驱真浏览器/IM API | 已接 | MCP | 已有 |

**现在就接这 3 个(Phase-1 闭环"语音→传统蒙文→竖排图"里 CC 碰不了的部分)**:**① ASR/TTS · ② Mongolian MCP · ③ 汉蒙 MT**。它们既是产品 provider(dev 代码集成),也挂成 MCP 手让 qa/mongolist 直接调来测"输出是不是传统蒙文"。

### 4.3 手的隔离机制(杠杆 + 凭证)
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
- 维度 A 角色自治类 = `team/roster.yaml` 的 `autonomy`(真相源)。维度 B 动作风险档 = 策略判定。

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

---

## 7. 落地优先级(roadmap)
- **现在**:核心套件 superpowers 装上各 CC;给 core profile 配 7 硬门 `greenlightRequiredFor`;**接 3 个产品手:ASR/TTS · Mongolian MCP · 汉蒙 MT**;开建 mongolist `encoding-review`。
- **跑顺后**:business plugins 按角色装;autonomous core 切 `approvals.mode: smart`(L2);建周期复盘棘轮。
- **扩规模**:image-gen/视频/CN 社媒(HITL)、critic worker(L3)、cron(L4)——任务拉动再接。
- **始终**:方法论上 profile、执行上 workspace、编排走 Kanban、经营留人;7 硬门永久人工。

## 附:源
正交轴 `orthogonal-layers-and-orchestration.md` · 治理 `hitl-governance.md` · 手隔离 `workmode-pattern.md` · 角色 `team/`(roster.yaml/TEAM.md/profiles) · 调研出处与 stars/license `team-references.md`(superpowers/anthropics-skills/knowledge-work/coreyhaines31/seo-geo · playwright-mcp/lark/codex/mongol_code/HarfBuzz/manim-mcp/xiaohongshu-mcp 等)。CC 的 6 permission modes 与 CLAUDE_CONFIG_DIR 多配置:Claude Code 官方文档。

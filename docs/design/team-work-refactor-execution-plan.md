---
doc: design
title: "执行计划 — ADR 0038(/team↔/work 命令面)+ 0039(每项目资产中心化)落地"
adrs: ["0038", "0039", "0004", "0037"]
last_reconciled: "2026-06-22"
---

# 执行计划:0038 + 0039 落地

> **transient 执行计划**(实现完成后,现状归 [command-surface](command-surface.md) + [per-project-home](per-project-home.md),本文留作落地轨迹)。
> 实现**在分支上做,不直接推 master**(代码改动比文档风险高)。每阶段独立可验、**迁移期零回归优先**。
> 勾选 `[x]` 标完成。真相源 = 代码;每阶段完成把现状补进对应 design 章节 + `last_reconciled`。

## 依赖与顺序(为什么这个次序)

```
P0 roster 去硬编码(独立·trivial)
        │
P1 ★地基:0039 中心化(squad 存储 + .oc/ 锚 + brain-mcp 意图)   ← 物化层依赖它
        │
P2 物化层(apply.sh 库化 + enable/disable 原语 + SessionStart)  ← 命令依赖它
        │
P3 命令面(work.md 加 plan / team.md 删C加enable)
        │
P4 安全提全局 + 切默认 disabled + 端到端收口
```

**零回归铁律**:P2 把 apply.sh 改"库 + 按 squad 物化"时,**默认 all-enabled(= 完全等于现行为)**;只有等 P2 的 enable/disable + SessionStart 物化、P1 的 squad 读写都验稳,P4 才把默认切 disabled。任何一步都能停在"和今天一样"的安全态。

---

## P0 — roster 去 cto "唯一" 硬编码(地基·低风险)✅ 完成 2026-06-22
**目标**:让"能拆卡 = 持 kanban-orchestrator 能力"在 roster 文案上也成立(机制本就支持多编排器)。
- [x] `team/roster.yaml:49` cto descriptor → "通用/默认编排器(持 kanban-orchestrator;领域编排器可在各自域内拆卡,非 cto 专属)"。
- [x] 重生成:`gen-team.sh` → TEAM.md/roster.v1.json/portal.json(28 agent / 0 orphan / 0 no-desc)。
- **验**:[x] cto `is_orchestrator` 仍 True(能力未动);[x] `selftest_team` 24/24 绿。
- **风险**:无(文案)。

## P1 — ★0039 中心化地基(squad 存储 + .oc/ 锚 + brain-mcp 意图)✅ 代码完成 2026-06-22(待部署验)
**目标**:每项目 squad 能脑侧按 slug 存、手经 brain-mcp 取;`.oc/` 锚统一。**这是物化层的前提**。
- [x] **squad.yaml schema**:`enabled: {profiles, skills, mcp, plugins}`;`projects_registry.squad_path(slug)`;`hermes-home/projects/README.md` 加一节。
- [x] **brain-mcp 意图**:新 `brain-mcp/squad_api.py`:`squad_get(project=)` / `squad_set(project=, kind=, enable=[], disable=[])`(幂等);用 `P.slug_only`(无 board-exists 守卫,squad 先于 board 存在)。
  - ⚠️ **注册到座舱面**(`server.py` 在 TEAM_INTENTS 块内 register),**非 hand 面** —— 因 ADR 0011"thin 手恰好 9 意图"失明不变式;`/team enable/disable` 是 founder 座舱动作。**worker JIT 物化是否需 squad_get 到 worker 面 = P2 决策**。
- [x] **.oc/ 锚统一**:`project.py:_marker_slug` 读 `.oc/project` 优先 + legacy `.oc-project` 兼容;`projects_sync.py` 远程壳改写 `.oc/project`(一行 slug)。
- [x] **selftest_squad** 11/11:_read/_write 往返 + enable/disable + `.oc/project`/legacy/优先级。
- **验**:[x] squad 往返(模拟跨进程读同 slug);[x] `.oc/project` + legacy 都解析同 slug;[x] selftest_project 27/27、selftest_projects 全绿(resolve/建壳回归)。
- **风险**:动 `project.py` resolve → 已保 legacy 兼容 + 既有 selftest 全绿 ✓。
- **🔲 待部署**:改 brain-mcp 源码 → `--force-recreate brain-mcp`(挂载改 py 须 force)+ 真 MCP 客户端打 squad_get/set。**需 founder 显式 OK 才动 live 脑**(reflux-v3 运行态保护)。

## P2 — 物化层(apply.sh 库化 + enable/disable 原语 + SessionStart)✅ 代码完成 2026-06-22(待部署验)
**目标**:profile 装本地库 + 按 squad 物化到可见位;手侧 enable/disable 本地瞬时;session 重启恢复。
- [x] **apply.sh 库化**:全部角色 spec → 本地库 `~/.claude/agents-library/`;**`OC_SQUAD_DEFAULT=all`(默认迁移期)也铺可见位 = 零回归**,`=squad` 则只装库交 squad-sync;profile 文件**去 card PREAMBLE → 纯 spec**(角色身份+职责边界,无"卡"字样)。
- [x] **enable/disable/jit 原语**:`team/bridge/cc/hooks/lib/squad-sync.py`(jit 纯本地库→可见;sync/enable/disable 经脑 squad_get/set + 缓存降级)。**worker 用 jit(纯本地)→ 不需 squad_get,ADR 0011 失明不破**。
- [x] **共享 brain-mcp 客户端** `hooks/lib/oc_mcp.py`(生产侧,不依赖 e2e;squad-sync 复用,去重)。
- [x] **SessionStart 物化钩子** `hooks/squad-restore.sh` + ambient.yaml:按 slug squad_get→物化;脑不可达→缓存降级;**自门控**(未配置 squad=no-op,迁移期不剪 all-enabled)。
- **验**:[x] apply 迁移模式 19 库/19 可见;squad 模式 19 库/0 可见;[x] profile 纯 spec(grep 无卡语言);[x] squad-sync jit/sync/disable/enable + 缓存降级 + 不删用户自有 agent(selftest 7/7);[x] selftest_projector 30/30(纯 spec 断言);squad 11/11。
- **风险**:已隔离 HOME 验,未碰真 `~/.claude`;默认 all-enabled 保零回归。
- **🔲 待部署**:同 P1,brain-mcp force-recreate + 真客户端验 squad_get/set。

## P3 — 命令面(work.md 加 plan / team.md 删 C 加 enable)✅ 代码完成 2026-06-22(待部署验)
**目标**:拆卡迁 /work;/team 收为队伍 + enable/disable。
- [x] **work.md** 三态:A 领卡执行(step2 加 **JIT-enable assignee** + **spawn 注入 card 收窄壳**)· B `/work plan`(软分派单卡park/完整拆解 + 多编排器 + 两阶段 + 递归 + 硬落卡 + 边界纪律 + cockpit-only)· `/work <卡号>`。
- [x] **team.md** 重写:删 §C 拆卡/`/track`并入/equip 旧动词;A 看团队 · B `<问题>`只读咨询(吸收"该开什么"推荐,equip.py 后端) · **C `/team enable|disable`**(按 kind 路由:profile→squad-sync、skill/mcp→squad_set+projector) · D discuss;**修 team_surface drift**(路由=描述本身,ADR 0033)。
- [x] 残留命令引用全清:equip 两 hook + ambient + brain.md 的 `/team equip`→`/team enable`、`/team cto 拆卡`→`/work plan`。
- **验**:[x] frontmatter 可解析;[x] apply 物化 work.md(含 plan)/team.md(含 enable);[x] 全 brain-mcp selftest 回归绿(squad11/project27/projects/projector30/team24/persona12);[x] 无 `/team equip|cto` 残留。
- **🔲 部署后端到端**(P4):`/work plan` 单卡+完整、`/team enable`+本地委派、JIT spawn —— 需真 brain-mcp。

## P4 — 安全提全局 + 部署 + 端到端 ✅ 完成 2026-06-22(默认仍 all,切 disabled 见下)
- [x] **7 硬门提全局**:新 hook `gate-discipline.sh`(intent session-start,gate oc-project=任何 OC 项目)注入 7 硬门 standing,**本地委派 + /work 跑卡两模式都覆盖**;+ ambient 注册。/work 跑卡仍标硬门(work.md step3)。
- [x] **部署**:brain-mcp 两实例重启(加载 squad_api;预检容器内 import OK);apply.sh 部署真 `~/.claude`(库19/可见21、hooks+lib+命令、dev.md 纯 spec、brain-mcp 注册)。
- [x] **修真 bug**:`team_tools.project_roster` 全局判据 漏 `*`(roster v2 缺省 project:"*")→ team_surface(<proj>) 返回空、/work plan 路由面空。修为"空或 *=全局";+ selftest_team 回归门(26/26)。
- [x] **端到端(活脑 :8932)**:见下矩阵 —— squad set/get/disable + configured · production squad-sync sync/enable/disable→活脑→物化 · team_surface 24 角色含 cto · 两阶段 scope · worker :8930 恰好 9 意图(ADR 0011 失明)· gate/squad-restore hook 触发。
- [ ] **切默认 disabled**(唯一遗留,**故意延后**):`OC_SQUAD_DEFAULT` 默认仍 `all`(=旧行为零回归)。切 `squad`(默认 disabled、squad 驱动)需多 session 真 CC 委派验证后再翻,可秒回退(改默认值)。当前 all 模式下 squad/enable/disable/JIT 全可用,只是 apply 仍铺满可见位。

## 端到端测试矩阵(已验)
| # | 场景 | 结果 |
|---|---|---|
| 部署 | 两 brain 实例重启 + apply 真 ~/.claude | ✅ up;库19;hooks/命令/纯spec 都对 |
| squad wire | squad_set/get/disable(:8932)+ configured | ✅ 往返正确 |
| squad-sync | production sync/enable/disable → 活脑 → 物化 | ✅ enable[dev,qa]→物化2;disable→1;sync 按脑物化 |
| 降级 | 脑不可达 → 缓存物化 + 不删用户 agent | ✅ selftest 7/7 |
| 路由契约 | team_surface(one-creator) 24 角色含 cto;scope 收窄 | ✅ 24;leadership 子树 3 |
| ADR 0011 | worker :8930 工具数 | ✅ 恰好 9,无 squad |
| 硬门 | gate-discipline hook 注入 7 硬门 | ✅ 合法 JSON |
| 迁移安全 | squad-restore 未配置=no-op,不剪 all-enabled | ✅ 21→21 |
| selftest | team26/squad11/projector30/project27/persona12/squad-sync7 | ✅ 全绿 |

> 待真 CC 多 session 验(非脚本可达):`/work plan` 实际拆卡落板、本地 `/team enable`+对话委派、session 重启 squad 自动恢复(SessionStart hook 在真 CC 启动时机)。机制已全绿,差真人跑一轮。

## claude -p mock e2e(2026-06-22,Opus 4.8,计量通道)✅ 两尾巴过
用 `e2e/lib/cc-mock.sh`(headless `claude -p`,三重成本门,计量池)mock 真人:
- **Tail A `/team enable dev qa`**:LLM→`/team` skill→`squad-sync enable`(Bash)→**脑侧 squad.yaml=[dev,qa]**+物化。✅
- **Tail B `/work plan 登录页`**:LLM→`team_surface`(描述路由)→**选 `cto`(持 kanban-orchestrator;判定"无领域编排器→通用路由")**→3 卡草案(dev/dev/qa+依赖)→**未 commit**(硬门尊重)。✅ tools=[Bash,Skill,ToolSearch,team_surface,work_next]。
- 过程修真 bug:① `apply.sh` 未传 `OC_TS_IP` 时把 brain-mcp 注册成坏值(`http://x:8932`)→ 重注册 `100.80.85.62:8932`(**部署铁律:apply 须带 `OC_TS_IP`**,见 [[brain-mcp-live-and-registration]])。
- 政策核实:6-15 的 Agent-SDK/`claude -p` 计量拆分**已暂停**,官方 `claude -p` 仍走订阅、受支持、**非封号线**(只 brain 拿 OAuth 当后端那个 shim 才是);当时 529 = 6-22 Anthropic 线上故障(Sonnet 4.6 抖,Opus 4.8 已恢复),换 Opus 4.8 即过。

## 日后增强:CC/Codex subagent 字段没吃满(记下,以后做)
OC 物化的 agent 现只用 CC 原生字段子集(`name`/`description`/`tools`/`skills`/`mcpServers`)。CC 原生还支持、可按角色增强的:
`disallowedTools`(denylist)· `permissionMode`(每角色权限档)· `maxTurns`(轮数上限)· `model`(每角色模型)· `hooks`(角色级钩子)· `memory`(user/project/local)· `effort` · `isolation: worktree` · `color`。
Codex .toml 侧对应可吃:`model_reasoning_effort` · `sandbox_mode`(读写档)· `nickname_candidates`。
→ 日后据角色风险/成本给每角色设 permissionMode/maxTurns/model 等(如高危角色 read-only + 低 maxTurns)。本次不做。

## ★ squad 硬门机制(2026-06-22 定稿,选 B)+ 两平台
实测 CC **不热重载** agent(mid-session 物化的 Agent 工具看不到)。两平台按各自天花板实现 squad(脑侧 `squad.yaml` 真相不变):

| | 物理策略 | 门机制 | 热更 | 选择方式 |
|---|---|---|---|---|
| **CC** | **全加载**(所有角色 .md 都在 active) | **PreToolUse 钩子硬 DENY**:读 `tool_input.subagent_type`,非本项目 squad 的 OC 角色 → `permissionDecision:deny`(内置 agent 放行) | **live、零重启**(钩子每调用读 squad 缓存) | 自动委派(description)+ 显式 |
| **Codex** | **只装 squad**(只写 enabled 角色的 `agents/<role>.toml`) | **文件在不在**(PreToolUse 不覆盖 subagent 调用、SubagentStart 不能 block → 无 hook 门) | 改 squad → 重生成 .toml(重 apply);热重载未文档化 | **显式-only**(Codex 无自动委派) |

- **选 B(默认全拦)**:squad 未配置 → CC 钩子拦所有 OC 角色(内置放行)、Codex 不写任何角色 .toml = **就当没 team**。enable 后才放行/才写。
- **CC live 关键**:enable/disable 改脑 + 本地 squad 缓存 → PreToolUse 钩子每次调用读缓存 → **即时生效不重启**(解决热重载死结)。
- **Codex 前提**:需 codex-cli 升到带 subagents+hooks 的版本(0.138.0 可能 predate);Codex 是远程 Windows 盒子,adapter 代码可在 repo 写,**验证需上盒子**(a-win 桥 / founder 在盒子上)。

### ✅ 实现完成 2026-06-22(CC 全验 · Codex 代码+本地验,上盒待)
- **CC**(commit `5255e1b`):apply.sh 全加载 + hook matcher;`squad_gate.py`+`squad-gate.sh`(PreToolUse,matcher Agent|Task,选 B deny);`squad-sync.py` 重写成缓存管理器;squad-restore/oc-cc.sh 改刷缓存。**验**:gate 单测 + selftest 7/7、projector 30/30;**HOME 隔离 claude -p e2e 证 enable qa 后同会话即时放行(step3→4)、B 未配置全拦**。
- **Codex**(commit `827825f`):adapter 升级出 per-role `agents/<role>.toml`(squad-filtered,选 B),squad 查脑 :8932;sandbox_mode by tool-policy。**验**:squad=[dev]→只 dev.toml(有效 TOML)、B disable→空;bash 语法 + selftest_platform codex 绿。**待**:codex-cli 需带 subagents(0.138 可能 predate)+ 上盒端到端 + 富字段(mcp/skills/model)。
- **预存在无关失败**:selftest_platform `[hermes]` ambient adapter 缺(engines 声明 hermes ambient.supported 但无 bridge/hermes/apply.sh)—— 非本次改动,team/work 重构之外的 hermes 引擎 drift,留记。

## 遗留:`OC_SQUAD_DEFAULT` 翻 `squad`(founder 自主门)
默认仍 `all`(零回归)。翻 `squad`(默认 disabled、纯 squad 驱动)= 改 founder 日常手 UX(每项目首次需 `/team enable` 才有角色),且其唯一无法用 headless `claude -p` 验的点 = **SessionStart squad-restore 在真 CC 跨 session 启动时机能否赶在 agent 加载前物化**。故留作 founder 在真 CC 里试一轮后自己翻(改默认值,可秒回退)。实现/部署/机制 e2e 全部完成。

## 端到端测试矩阵(P4 验收)
| # | 场景 | 期望 |
|---|---|---|
| T1 | `/work plan` 一句话 | 单卡草案 → 点头 → 落板 |
| T2 | `/work plan` 复杂目标 | 多卡带依赖草案 → 点头 → 落板 |
| T3 | `/work` 领卡 | JIT-enable assignee → spawn → work_signal 回写 |
| T4 | 本地无卡:`/team enable dev qa` → 对话 | 原生委派给 dev/qa,无看板 |
| T5 | session 断重开 | SessionStart 按 slug 恢复 squad |
| T6 | 跨机(手≠脑) | 手经 brain-mcp squad_get 拿到同 slug squad |
| T7 | 非 git 项目目录 + `.oc/project` | resolve slug + squad 正常 |
| T8 | 脑不可达 | 落盘副本可用 + "未对齐"提示 |
| T9 | `/team <问题>` | 推荐该开哪些角色+能力(只读) |
| T10 | 多编排器 | 给某角色 bind kanban-orchestrator → `/work plan` 能路由到它 |

## 落地纪律
- **分支做,不推 master**(代码);每阶段一个 commit,message 引 ADR 0038/0039 + 阶段号。
- **brain-mcp 改 py → `--force-recreate brain-mcp`**;改 env 须 force(记忆)。
- **隔离 HOME 先验**(`OC_CC_HOME`=临时目录)再碰真 `~/.claude`。
- **vendor 不碰**(本次全在 team/ + brain-mcp + docs;不动 hermes-agent/webui fork)。
- 每阶段完成:更新本文件勾选 + 对应 design 章节现状。

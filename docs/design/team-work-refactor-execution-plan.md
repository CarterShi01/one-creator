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

## P3 — 命令面(work.md 加 plan / team.md 删 C 加 enable)
**目标**:拆卡迁 /work;/team 收为队伍 + enable/disable。
- [ ] **work.md**(`team/bridge/commands/work.md`):加 `/work plan`:
  - 软分派(一句话→单卡 park;目标→完整拆解:进任意 kanban-orchestrator 角色 + 两阶段路由 + 递归);
  - 硬落卡(点头才 `team_commit`);头部带"先问要不要上板"边界纪律;cockpit-only 说明;
  - 跑卡:**JIT-enable assignee**(库→可见位)+ **spawn 时注入 card 收窄壳**(本卡 scope/不碰 board/suggest-not-create)。
- [ ] **team.md**(`team/bridge/commands/team.md`):
  - 删 §C 编排段、删 "/track 并入" 说明、删 equip 旧动词;
  - 加 `/team enable|disable <资源>`(接 brain-mcp squad_set + 本地物化原语);
  - `/team <问题>` consult 吸收"该开什么"推荐(`equip.py` 降为后端引擎);
  - **修文档漂移**:team_surface 已不返回 native `kanban_decompose` system_prompt(ADR 0033)→ 路由 = 描述本身。
- [ ] apply.sh 命令物化:确认 work.md/team.md 按 surfaces 投;退役命令 prune 名单更新(track 早已在)。
- **验**:① `/work plan "修登录"`→单卡草案→点头落;`/work plan "重构支付"`→多卡带依赖草案;② `/work` 领卡 JIT-enable assignee 能 spawn;③ `/team enable dev qa` 后本地直接对话能委派;④ `/team <问题>` 给推荐。
- **风险**:命令 spec 改动靠 LLM 遵循;端到端要真跑(隔离 HOME + 真 brain-mcp)。

## P4 — 安全提全局 + 切默认 disabled + 端到端收口
- [ ] **7 硬门提全局**:写进 driver SOUL / 手 CLAUDE.md(本地 + 看板两模式都覆盖);确认 /work 跑卡仍标硬门。
- [ ] **切默认 disabled**:P1-P3 验稳后,apply.sh 默认从 all-enabled → 全 disabled(squad 驱动);首跑提示"用 /team enable 组队"。
- [ ] **文档 reconcile**:command-surface.md / per-project-home.md / commands/README.md 补"已实现"现状 + file:line + `last_reconciled`;本执行计划勾完。
- [ ] **端到端测试矩阵**(下表)全过。
- **风险**:切默认 disabled 是行为变更的最后一步,放最后且可秒回退(改默认值)。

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

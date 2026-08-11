---
doc: design
title: "交互对齐 — 手(CC/Codex/Hermes)↔ Brain 的统一语义面"
status: current
summary: "手侧命令是 Brain 业务语义的薄适配,Hermes 是常驻 Provider 手而非整个大脑;Card/DAG 与 run 统一经 Execution,Provider Home 只保留原生 profile/session/memory/cron。"
adrs: ["0113", "0112", "0110", "0011", "0013", "0020", "0021", "0004", "0009", "0029", "0093", "0094"]
last_reconciled: "2026-08-12"
---

# 交互对齐(手 ↔ Hermes)

> **修订提示(2026-08-06):** 本章 §4-§8 仍记录旧 `/team`/`/work` 对齐方案的历史细节;
> 当前命令面权威已改为 `/do`/`/next`/`/learn`/`/brain`,见
> [`command-surface.md`](command-surface.md)、ADR 0093 与 ADR 0094。读取旧章节时只保留
> “手薄、Hermes 原生、brain-mcp 复用同一底座”这些不变量,不要照旧命令名实现。

> **2026-08-12 再修订:**ADR 0112 又取代了本章中“复用 Hermes Kanban”的实现结论。
> 当前底座是 Backlog Card/DAG + `oc.db` lease/run event;`kanban_*` 仅保留为 Brain 兼容门面名。
> 以下有关 `hermes_cli.kanban_decompose`、`kanban.db`、`score_native.py` 的段落只是决策史,
> 不是可实施 current contract。当前执行边界以
> [`control-plane.md`](control-plane.md)、[`card-sources.md`](card-sources.md)为准。

> 本章讲**外部手(现行 CC,以后 Codex)的交互层怎么和 Hermes 原生对齐** —— 让你在 plain CC 和 OC 之间
> 自由切换,且 **CC / Hermes chat / Hermes CLI** 三处体验一致。
> ⚠️ **含已落地与待落地两部分**:§1–§7 是设计,**§8 明确标哪些已在分支 `work/oc-cc-smoothness`(P1–P5)、
> 哪些还只是定了没做**;**§9 = 严格三层 + 纵切重构(已落地,30 工具→12 意图,分支 `refactor/brain-mcp-intent-layering`)**。先看 §8/§9 再读细节。

## 1. 核心:OC 是"文件夹属性",不是"模式"

默认 plain CC;OC 能力**按上下文自动浮现**,不是你手动进入的模式。

- **门 = 两级(锚驱动,ADR 0040;创始人 2026-07-04 拍板统一口径)**:
  ① **锚是硬前置**:`.oc/project` 锚(或 `OC_PROJECT` env)在 → 是 OC 项目;**没锚硬静默**(不查脑,
  不回落 git-remote/basename,消除撞名误激活)——接入=显式 `oc-init` 建锚(见 [`onboarding.md`](onboarding.md) §3);
  ② 有锚之上,**chrome 冒不冒头**默认再看 board 有没有【活卡】(todo/ready/running/blocked):有 → 开场列队列、
  board-feedback;全 done/archived → 提示层自动回静默,体感=纯原生 CC(广播模式 OC_GATE_ANY_PROJECT 锚在即激活)。
  代码:`team/materialize/compile/cc/hooks/lib/oc-gate.py` + `oc_project.py`(唯一锚判据,与 squad_gate 共用)。
- **工具 ≠ 门**:brain-mcp 工具(consult/team_commit/…)注册一次后**任何会话都在**;门只管被动提示,不管工具。
  所以"看这活该给谁"这类能力**随时够得着**,不依赖 chrome 或 persona。

## 2. 共享底座 + brain-mcp = 薄复用门(一致性不变量)

```
共享底座 = 原生 Hermes 函数(hermes_cli.kanban_decompose / roster / memory / board)
  ├─ Hermes(chat=CLI) → 直接调原生(它就是脑)        ← 无命令,原生/自动
  └─ 外部手(CC/Codex)→ 经 brain-mcp(薄 façade,复用原生)→ 显式命令调
                        brain-mcp 不重实现,只是"手伸进脑的门"
```

**一致性焊点 = 不变量:`brain-mcp 永远薄复用原生、绝不重实现`。** 这样多少只手经它够到的都 == Hermes 原生的。
- 已有正例:`plan_tools` reuse `hermes_cli.kanban_decompose`(NOT reimplemented)。
- 反例(待修,见 §6):`team_tools.consult` 现在是个自造的关键词 router → **违反不变量**。
- ~~该做成 CI 不变量:consult 引的 prompt 必须 == 原生 `_SYSTEM_PROMPT`~~ → **ADR 0033 步① 撤销**:复刻原生私有 prompt 本身是脆耦合,已删;路由面=描述(ADR 0016),CI 不变量改守残留 kanban_db 面(`selftest_hermes_contract`)。

## 3. "三处" = 其实只有两个运行时

`oc chat` 头里写死:**Hermes chat(webui)和 Hermes CLI 跑同一个 Provider Agent,共享 Storage `provider.hermes.home`**(profile/skill/provider-memory/session)——
"换入口,不换脑"。→ **它俩一致是免费的**(定义一次都有)。真正要工程化的只有 **CC ↔ Hermes-agent**。

- **命令是【手侧】的(per-hand 物化,#6)**:command-spec 单一源 = `team/core/commands/*.md`(平台中立,Phase 1 提层),按 frontmatter
  `surfaces:` 物化进各只手 —— `cc`(现行 `~/.claude/commands/`)/ `codex`(将来同份 spec)。机制见 `commands/README.md`。
- **绝不物化进 Hermes(§4 不对称)**:`/team`/`/work`/`/learn` 在 Hermes 都是**原生**(对话拆派 / dispatcher 自动跑 /
  原生学习),硬给它配 skill 是倒退。所以**不是** roster 那种"两处物化"——roster 物化角色,命令只物化进手。
- **三处一致真正焊在 §2 的不变量**(brain-mcp 薄复用原生 contract),**不是**焊在"命令物化到 Hermes";路由面 = 同一份 roster 描述(ADR 0016/0033;原 `selftest_routing` 逐字比对已退役,改由 `selftest_hermes_contract` 守残留 kanban_db 契约面)。

## 4. 四个手命令 = 人↔脑交互的正交基(够到原生的假肢,不对称)

四轴正交基(旧名):`/work`=执行 · `/team`=规划 · `/learn`=回流 · `/brain`=问脑/理解。
前三**对脑做事**(功能),`/brain` 是外部手到 Hermes 的临时问答通天窗,本地 guide 只是兜底说明。
都是外部手的假肢;Hermes 侧全是原生/自动,一个命令都不要。

| 手命令 | 轴 | CC(显式敲) | Hermes(chat/CLI,原生) |
|---|---|---|---|
| `/work` | 执行 | 拉卡(CC 是 pull 型外部手),work_next/work_signal | **dispatcher 自动派 native worker**(push),不用敲 |
| `/team` | 规划 | 让 CC Opus 套原生 prompt 拆,team_surface/team_commit(座舱) | **跟 orchestrator profile 对话本身就是 team** |
| `/learn` | 回流 | 把学习送回脑(机制=reflux,learn_deposit) | **Hermes 原生学习闭环(直接写自己记忆)** |
| `/brain` | 问脑/理解 | 默认把自然语言问题经 `agent_run_*` 交给后台 Hermes;需要说明 OC 时本地渲染 guide | **Hermes 是被问的脑本身**,不需要物化 `/brain` |

> **`/learn`/`/brain` 是纯外部手专有**:Hermes 是脑——原生就在学习(background_review/memory),
> 也原生能回答问题;`/brain` 只是手侧通天窗。
> **`/brain` 是第 4 也是最后一个命令**:补"问脑/理解"这条轴;以后 meta 需求进它的自然语言入口,封顶命令数。

## 5. `/team` — 统一规划(咨询 ↔ 拆 ↔ 落卡,一条对话,递归)

合并"咨询"和"拆卡执行"为**一个命令、一段对话**——解决两命令割裂导致"咨询时给的意见落卡时丢失"。

- **一条对话共享上下文**:`/team [目标]` 进规划对话 → 咨询/预览 → 你边聊边改 → **你显式点头才 `plan_commit` 落卡**。
  - **落卡永远显式确认**,不做"带参数=静默落卡"(对共享 board 的写不该 surprise);咨询本身即预览,所以零额外负担。
  - `/track`(P3)**退役并入** `/team` 的简单情形。
- **规划对话化 / 执行委派化**:roster **进 `/team` 时项目作用域加载一次**(只本项目角色+共享 core,~5-10 个,不是全 22),
  咨询执行复用;**subagent 只用于执行**(落卡后 `/work` 起角色 subagent 干)。→ 化解"别浪费 vs 要共享上下文"。
- **递归(profile 是棵树)**:roster 的 division+tier = 树边。`/team` 列本层节点;`/team <task>` dry-run 路由;
  `/team <role>` **进子节点**(起该 role 的窄身份 subagent)→ 若它是 orchestrator,里面可再 `/team`/落卡 → 深度无限
  (= Hermes 看板 orchestrator 链)。**谁能再拆 = roster 的 tool-policy 决定**(orchestrator 节点有 plan_commit,leaf 没有)。
- **诚实差别**:CC "进子 profile" = 起 subagent(委派/借视角对话),**不是** Hermes webui 那种常驻并行 profile session。

## 6. consult 的"一致"= 面 + prompt 同源,LLM 故意不同

"一致"**不是路由结果完全相同**,而是:**路由面(roster 的 description)和 Hermes 看到的同源;LLM 故意不同。**

- **路由契约(同源)= 物化出的 profile description**(`gen-profiles` 给原生 `_build_roster` 的那份)。三家
  (Hermes 拆卡 / CC `/team` / eval)路由**同一份角色描述**。**ADR 0033 步①(2026-06-19):去掉了「`import` 原生
  `kanban_decompose._SYSTEM_PROMPT/_USER_TEMPLATE`」那层** —— 那是对 Hermes 私有符号的最脆耦合(下划线、无契约、
  升级即断)。路由面**本就是描述**(ADR 0016 owns 退役),CC 读描述用 Opus 自路由即可,不需复刻原生 prompt 包装。
- **LLM(故意不同,省钱)**:Hermes/eval 用 ① 便宜模型(cli-proxy/brain-model,给异步);**CC `/team` 用 CC 自己的
  Opus(flat 订阅 0 边际 + 更聪明,给交互)**。→ **除 LLM 外同源 = 同一份描述**。
- eval 保真路径:`score_native.py` 的 `OC_SCORE_MODE=native` 走**公开 CLI** `hermes kanban decompose --json`
  (非私有 prompt import);日常 gate 走 `classify`(自建 prompt、不碰 hermes 内部)。

## 7. `/learn`(机制 reflux)— 自动触发 + 判断把关(别纯手动,也别原样 dump)

reflux 是手专有桥(§4)。两个极端都不对:**纯手动 = 漏**(靠模型记得 = 必漏 = 背叛"不锁死");
**纯自动 dump = 污染**(违反有界/联邦记忆,跨项目污染是头号反模式)。

→ **照抄 Hermes 原生形态(background_review:自动但筛)**:**触发自动 + 内容判断把关**。
- 触发自动(会话末/周期,别靠模型记得)→ 不漏;内容只上浮"会改变未来跨任务决策"的 → 不污染。
- 落项目记忆(git)+ 每周 reflect 摘要 → **founder 可在周报里看回流了啥、随手 prune**。
- 2026-08-06 收口:不再装 OC 自定义学习提醒 hook;Claude Code auto memory 管本地学习提醒,
  OC 只保留显式 `/learn` / `learn_deposit` 落点。
- **分阶段**:显式上报先稳住;别在判断没验前全自动。

> **`/learn` 的当前管线(2026-08-06 收口)**:`/learn` 是**过程命令**(非参考),
> 完整管线 = **①判断/筛 → ②蒸馏 → ③定向(流向不同实地)→ ④回流/落 → ⑤沉淀**;①②③④ 都收进
> `/learn` 的人工确认流,⑤留给 reflect cron。**演进纪律:复杂化时长在 `/learn` 命令内部**(吸收需要人在环的
> ②蒸馏/③定向决策:该进项目还是上浮全局〔带审批〕、沉哪个角色 skill、热 memory vs 冷 notebook),**异步⑤留 cron,不开新命令**(守"封顶")。
> **可证伪触发**(到了再做,否则 YAGNI):"全进项目记忆"太糙需项目/全局分流 · 重复 deposit 需去重 · 需 memory↔skill 显式分流 · notebook 冷晋升。

## 8. 状态:已落地(分支 `work/oc-cc-smoothness`,P1–P5 + 落地清单 #1–#8 全做)

P1–P5 打底 + #1–#8 收口,**本章设计已全部实现并各自测过**(每步 commit 带测试):

| # | 事项 | 落点 |
|---|---|---|
| **#1** | 门改 **gate-B(board 有活卡)** + 空队列闭嘴(修正 P1 钉错 marker) | `hooks/lib/oc-gate.py` + 4 hook + projector |
| **#2** | **历史:** `/team` 统一命令(咨询↔拆↔落卡一条对话 · 显式落卡门 · 递归 · 项目作用域 · 执行下放 subagent);当前已由 `/do` 取代 | `command-surface.md` · `team/core/roles/cto.md` |
| **#3** | ~~consult 暴露原生 `_SYSTEM_PROMPT`+roster~~ → **ADR 0033 步① 改:`routing_surface` 只返 roster 描述,CC 读描述自路由(去私有 prompt 脆耦合;路由面=描述本身,ADR 0016)** | `brain-mcp/domains/team/routing.py` |
| **#4** | **`/track` 退役**并入 `/team`(projector 删 stale,不碰用户命令) | `project.sh` |
| **#5** | ~~routing 必须 import 原生、prompt==`_SYSTEM_PROMPT`~~ → **ADR 0033 退役 `selftest_routing`(它在给一个已删的耦合兜底);改由 `selftest_hermes_contract` 守残留 kanban_db 面** | (retired) |
| **#6** | **command projector** = per-hand 物化(`surfaces:` 声明 cc/codex);**绝不进 Hermes**(动词原生,不对称) | `commands/README.md` · `project.sh` |
| **#7** | **reflux 显式上报 + 判断把关**:退役 OC 自定义学习提醒 hook;平台原生 auto memory 提醒本地学习,OC 只收明确 `learn_deposit` | `learn_api.py` / `reflux.py` |
| **#8** | **项目作用域 `/team` roster**:`project_roster` 按 `project:` 标签过滤(本项目+全局) | `team_tools.project_roster` |

> 唯一上线动作:每用户 `team/materialize/compile/dispatch.sh cc --apply`(装命令/hook/gate helper/注册 brain-mcp);brain-mcp 改动需
> 部署箱 pull+重启(routing.py/team_tools 已同步部署箱测过)。`cto.md` 需 `install-team` 重生成 SOUL 才上线。

> 另:e2e 阶段(已入 master)还挂着两条 **brain-mcp 健壮性建议**(非本章主线):① `P.resolve` 对无 roots 客户端
> **fail-fast/超时**;② `_io` 的 `3×busy_timeout` 重试设总等待上限。详见 `e2e/report/oc-cc-iteration-findings.md` #7。

> 另:e2e 阶段(已入 master)还挂着两条 **brain-mcp 健壮性建议**(非本章主线,但相关):
> ① `P.resolve` 对"不带 board/project 又不报 roots"的客户端应 **fail-fast/超时**,绝不无限死等 `roots/list`;
> ② `_io` 的 `3×busy_timeout` 重试设总等待上限。详见 `e2e/report/oc-cc-iteration-findings.md` #7。

## 9. 严格三层 + 纵切分层(**已落地**,分支 `refactor/brain-mcp-intent-layering`)

> 起因:§1–§8 是已落地的"对齐",但 brain-mcp 曾对外暴露 **30 个横向铺平的工具**(意图 / 原语 / 脑侧家务混在
> 一个 flat 面),其中约 16 个是**裸工具**——手在对话里直调,绕过 `/team /work /learn` 前门,调用链无纵深。
> 本节落地:**严格三层 + 按能力纵切**,30 → 12 个意图工具,8 个写/家务原语移出手面、下沉 cockpit。

**总原则(决定所有归属):**
> **动作/写类能力 → 必须经 L1 命令(策展);只读 recall → L2 可直调(无副作用,hook 也靠它注入)。**
> 这条解掉"中间层只被最上层调用"对只读的尴尬:读无副作用、且 hook 本就在调它,故 recall 直调不破分层。

```
L1  外部前门（默认装进每只手 CC/Codex）——只有命令 + hook
    纵切① EXECUTE       纵切② ORCHESTRATE   纵切③ LEARN        横切④ RECALL(只读)
    /work               /team               /learn            (无命令)
    hook session-start  ─                   hook reflux-      hook board-feedback
         report-back                             deposit
      │ 命令/hook 调          │                    │                 │ 读直调 / hook 注入
      ▼                      ▼                    ▼                 ▼
L2  接口抽象层 = brain-mcp，按能力切【4 模块】，只暴露意图 op（~12）
    work_*  │ work_next · work_context · work_signal · work_alive · work_report
    team_*  │ team_surface · team_commit · team_roster
    learn_* │ learn_deposit
    recall_*│ recall_memory · recall_notebook · recall_board
      │  每个 op 内部【组合】原语，绝不把原语 1:1 转出去；只有 L2 能调 L3
      ▼
L3  Hermes 原生（脑，单写者）——手永不直接碰
    kanban_decompose._SYSTEM_PROMPT · build_worker_context · kanban_db · 学习闭环
    脑侧异步：bridge.tick(消费 signal→原生 complete/block) · sweep · digest

L0  卡内 subagent（失明层，tool-policy 已强制）：只 Read/Edit/Bash，零 brain-mcp
```

**30 → 12 的去向(硬结论):**

| 现工具 | 去向 | 理由 |
|---|---|---|
| awaiting_hand | `work_next` | EXECUTE 入口 |
| kanban_get (+attachment_get) | `work_context` | attachment 收进 context 内部 |
| signal | `work_signal` | 手唯一回写口 |
| kanban_check | `work_alive` | cancel 通道手侧 |
| report | `work_report` | 跨界发现 |
| routing_surface | `team_surface` | 路由契约 |
| plan_commit | `team_commit` | 落卡显式门 |
| roster_query · team_manifest · consult | `team_roster`(合 3 为 1,consult 内部兜底) | 现在 3 口做一件事 |
| reflux_deposit | `learn_deposit` | |
| memory_search/read/list | `recall_memory` | 合并查询口 |
| notebook_search/read | `recall_notebook` | 同上 |
| kanban_list/list_ready/boards/digest · my_work | `recall_board`(persona-aware:手 view=mine 只本人卡;座舱 view=list/boards/digest 全板) | 看板只读统一;整板视图非 orchestrator 即 denied(守 ADR 0011 失明) |
| **kanban_complete · kanban_block** | **移出手面 → cockpit_api(:8932)** | happy-path 手自己经 work_signal 落终态(2026-08-11 起,原文写"bridge 原生做" —— bridge 已删);底层 helper 仍在 kanban_tools |
| **~~kanban_claim~~ · kanban_cancel · kanban_comment** | **移出手面 → cockpit_api** | cancel/comment 是创始人座舱动作。⛔ `kanban_claim` **已整个退役**(2026-08-11,ADR 0112):领卡改走 `work_lease` 拿租约 |
| **~~kanban_sweep~~** | ~~移出手面 → cockpit_api~~ | ⛔ **已整个退役**(2026-08-11,ADR 0112):reclaim 由租约 TTL 事务内自动淘汰,promote 不存在了(`ready` 是 DAG 现算的派生量) |
| **memory_write · memory_ingest_adr** | **移出手面 → cockpit_api** | 手写记忆走 `learn_deposit`;直写 MEMORY=学习闭环/创始人(对齐"reflux 别喂 USER.md") |

**怎么把分层焊死(不靠自觉,用已有杠杆):**
1. **两实例 + 条件注册**(`persona.py` + `server.py`):thin 手实例 `:8930`(persona=hand)**只注册 9 个执行意图**
   (work_*/learn_deposit/recall_*);创始人座舱 `:8932`(persona=orchestrator)再注册 team_*(规划)+ cockpit_api
   原语/家务。**手 persona 干脆不注册 team/cockpit** → thin `tools/list` 恰好 9,写原语连出现都不出现 =
   ADR 0011 失明在 wire 上成立,不是纪律。(12 意图中 team_* 3 个是 cockpit-only,故手面 = 9。)
   > **ADR 0034 Phase 3**:注册真相源升级为 `surface.surface_for(principal, role)` 能力清单(`brain-mcp/kernel/boundary/surface.py`,
   > fail-closed),取代 `is_orchestrator()` env 二分。**向后兼容**:旧 `OC_MCP_PERSONA` 派生 role,两实例部署与
   > 9/12 意图分割不变;新增 principal 维度供审计/单独收权。完整 role-in-URL(单进程按连接发不同面)待 FastMCP 多挂载。
2. **brain-mcp 按纵切重组**:意图层 = `intent/{control,serve,cockpit}/` 三目录 —— `intent/control/{dispatch,work_api,learn_api}.py`
   (dispatch.py=team_commit/team_discuss,原 team_api.py 拆出的写半)/ `intent/serve/{team_read,recall_api}.py`
   (team_read.py=team_surface/team_roster,原 team_api.py 的读半)/ `intent/cockpit/{cockpit_api,squad_api}.py`,
   各薄包装现有 L3 适配层(`kanban_tools`/`team_tools`/`routing`/`memory_tools`/`notebook_tools`/`reflux`/
   `housekeeping`),**绝不 import hermes_cli**;`server.py` 退成按 persona 条件注册的瘦装配器。
3. **CI 不变量** `selftest_layering.py`(进 vendor-free 子集):*手面 ⊆ 12 意图、恰好 9 执行意图*、*写原语不在手面*、
   *每个 *_api 薄复用适配层不 import hermes_cli*、*server 无 @mcp.tool 且条件注册*、*命令 spec 引用 ⊆ 对应 persona 面*、
   *helper 未被误删*,漂了即红(对齐 `consistency-invariants-as-ci-rules`)。

**落地(2026-06-18,分支 `refactor/brain-mcp-intent-layering`):** 全量改名 + 移除 8 写/家务原语出手面;
RECALL = L2 可直调、不做命令;recall_board persona-aware 守失明;条件注册(非 call-time denied)。
Phase A–C + `/brain` + ADR 重编号已并入 master(a209859),vendor-free 自测 10/10、layering 19/19、
线上 wire 实测 thin=9 / 座舱=20。**专属 ADR = [0029](../adr/0029-brain-mcp-three-layer-intent-api-vertical-slicing.md)**(已落)。

> **wire 面演进注(2026-07-08 Mode B 实测校准)**:后续 ADR 0034/0036/0041/0050 增补后,现役 wire 实测
> **thin=12 / 座舱=24** —— thin 加了 `team_surface/team_roster/team_resources`(只读咨询下放打工面,/team 咨询
> 与 `.oc/team.json` 缓存刷新靠它);座舱另加 `squad_get/squad_set`(squad 权威,cockpit-only)、`team_discuss`、
> `team_resources`。上段 9/20 是当时快照,别拿来对表;分层原则(写经 L1 门 / 只读可直调)不变。
>
> **⚠️ 目录形态已被 ADR 0099 取代(2026-08-08)**:上面第 2 条的**纵切三目录**
> `intent/{control,serve,cockpit}/` 已不存在 —— brain-mcp 改为**按域分解**
> `domains/`(13 个域)+ `usecases/` + `kernel/` + `app/` + `offline/`。
> 意图层的 `*_api.py` 现在住 `app/`,L3 适配层住对应的 `domains/<d>/`。
> **"绝不 import hermes_cli"这条纪律没变,只是升级成了可机检的九条结构不变量**
> (`brain-mcp/tests/selftest_architecture.py`);当年的 `selftest_layering.py` 是它的前身。
> 现役面实测 **hand=39 / cockpit=94 / panel=56**,见 [`control-plane.md`](control-plane.md)。
> 骨架见 [`brain-mcp-architecture.md`](brain-mcp-architecture.md)。

### 9.1 recall 检索实现分级(2026-07-04 定;现在不动,只记触发条件)

**现状**:`recall_memory` / `recall_notebook` 的实现是**精确子串 grep**(逐行 `q in line.lower()`,
max 40 hits,无排序;`brain-mcp/domains/memory/memory_tools.py` / `brain-mcp/domains/notebook/notebook_tools.py`)。
语料 ~130 个 md(memories 67 + notebook 65),一轮 grep 全覆盖;语义容错靠调用方本身是 LLM
(多关键词改写重试 = agentic retrieval)。**embedding RAG 现阶段是负收益**:embedding 索引是派生状态、
源一改就漂移(违反 as-code 一致性不变式)、常驻向量库吃小机器、多一个可锁死依赖;OC 真正的
"检索排序"问题(团队路由面)已用 LLM 分类 + 混淆矩阵 eval 解掉。

**升级只按触发条件走**;`recall_*` 意图签名不变、实现在 L2 后面可换:
1. **L+1 词级排序(SQLite FTS5/BM25)** —— 触发:recall 漏召回真实积累("记过但换了个词就查不到")。
   零新依赖、~1 小时活,这已是"检索排序",不需要 embedding。
2. **L+2 embedding RAG(开源件,glue-only)** —— 触发:notebook/runlogs 涨到**数千条以上**,或 grep
   循环明显烧 token/漏召回。打法 = 挂现成 embedding MCP(qdrant/chroma/mem0 类),**藏在 `recall_*`
   接口后面**,对手/脑透明、可拔可换,不自建管线。语料范围 = 脑侧所有 md(runlogs 是**脑**的会话
   自归档,首选增长源);**手的 transcript 不上脑、不进此语料**,要查就地用手原生工具
   (纪律见 [`learning-lines.md`](learning-lines.md) §记忆边界与档案纪律)。

## 10. 第二观测维度:L1 运行时协作 + 全生命周期(动态视角)

> §9 是 brain-mcp 的**静态结构**镜头(分层 + 纵切:什么在哪层、哪个 persona 注册什么)。本节是**第二个镜头**——
> **运行时协作**:第一层(L1)那些件在一次完整任务里怎么咬合。同一模块,两个维度:§9 看"长什么样",§10 看"怎么动"。

### L1 全清单(按"谁消费"分 4 类)

| 类 | 是什么 | 谁触发 | 物化位置 |
|---|---|---|---|
| **A 人敲的** | 4 命令 `/do /next /learn /brain` · `@role`(直接点 subagent)· `oc-init.sh`/`team/materialize/compile/dispatch.sh cc --apply`(装/更新 L1) | **人** | `~/.claude/commands/` + 人手敲 |
| **B 自动注入给模型** | hooks(`session-start`/`report-back`=SessionStart · `board-feedback`/`equip-suggest`=UserPromptSubmit 等,全 gate 于 `oc-gate.py`)· `CLAUDE.md/AGENTS.md`(always-on)· **MCP 工具面**(tools/list:thin / 座舱,模型自主调) | **环境/模型**(无人敲) | `~/.claude/hooks/` + settings.json + brain-mcp 连接 |
| **C 模型下放** | `@role` subagent(卡内收窄执行单元,tool-policy 最小授权,**不带 brain-mcp 工具**——board I/O 归 driver) | **模型**(/work spawn) | `~/.claude/agents/<role>.md` |
| **D 人的"非 CC"旁路** | webui 仪表盘(看板 + 放行 blocked,ADR 0020)· 飞书通知(派卡/完成/blocked 推送,ADR 0018)· Happy(手机操控 CC,ADR 0018) | **人**(观察/放行/移动) | 脑侧 webui / lark / happy |

**分工(互补不重叠):** 命令=人发起的**显式过程入口**(一致+护栏)· hook=环境**自动补位**(开场 surface、回写纪律、增量反馈;不再做学习提醒)· MCP 工具=**模型的自主能力**(没注册的连看不到=失明)· subagent=**卡内收窄的手**· CLAUDE.md=**always-on 框架**· webui/飞书/Happy=**人的旁路**(不必坐 CC 前打字)。

### 全生命周期例子(`[L1:…]` 标每步哪个件在动)

场景:**给 monge-ai 加"分享卡片导出"**(前端+后端+测试+部署,中途跨界发现 + 卡住待放行 + 学到教训 + 新人上手)。

```
0  装机(人,一次)         [A oc-init]     oc-init.sh→tailnet 自检→pull→dispatch.sh cc --apply
                                           装 4 命令+4 hook+subagents+注册 brain-mcp:8932(座舱)
1  规划(人敲 /team,座舱)  [A /team][B session-start gate:无活卡→静默]
                          team_surface 拆草案→founder 改→"落卡"→team_commit 落 5 卡+DAG(单写者)
2  派发(脑自动)           [脑 dispatcher+bridge][D 飞书]  promote→bridge 代持→lark_notify 推 founder
3  领活(人敲 /work)       [B session-start:有活卡→注入][A /work][C @frontend]
                          work_next 列代持卡(run_id)→work_context 读上下文→spawn @frontend(write 类,无 brain-mcp)
4  跨界发现(模型)         [B work_report]  发现竖排蒙文整形超本卡→work_report(discovery,suggest=mongolist),不自建卡
5  干不下去(模型,自陈)    [B work_signal][B report-back 纪律]  缺线上桶写权限→work_signal(blocked)→bridge 原生 block
6  放行(人,旁路)         [D 座舱+飞书]  founder 看到「等你 YES」队列→配凭证→kanban_unblock(座舱内,不必回 webui)
7  完成回写(模型)         [B work_signal][脑 bridge run-id 守卫]  work_signal(done,PR#123)→bridge 原生 complete→qa promote
8  增量反馈(hook 自动)    [B board-feedback]  下个 prompt 注入"📋 2 卡完成,1 待你 YES"
9  学到东西(人/手显式)    [A /learn][MCP learn_deposit]  Claude Code auto memory 可提醒本地记忆;OC 经验显式分流到 memory/resource/team draft
10 沉淀(脑异步,闭环)      [脑 reflect cron]  周 reflect 按 role 喂 Hermes→procedural skill→team_resource_draft(人审)
11 新人上手(人敲 /brain)  [A /brain 参考命令]  partner /brain 看心智模型→/brain flow 看卡怎么走→/brain persona 懂失明
```

**咬合本质**:`/team`(人发起规划)→脑落卡→飞书/`session-start`(把活推到人眼前)→`/work`(人发起执行)下放 `subagent`
→`work_report`/`work_signal`(模型经工具面自陈)→`座舱`(人放行 blocked)→`board-feedback`(把结果推回人)→`reflux`+`/learn`
(把教训回流)→`/brain`(把整套讲给下一个人)。**命令管显式动作,hook 管别漏,工具管模型的手,webui/飞书/Happy 管人的旁路**——
环环咬合成"有人在环、失明可控、学习闭环"的回路。这是 §9 那张静态分层图**跑起来**的样子。

## 关联
- [`control-plane.md`](control-plane.md)(persona 两实例 / plan_commit 单写者 / 手失明)· [`execution-model.md`](execution-model.md)(bridge / source-agnostic 后端)·
  [`card-sources.md`](card-sources.md)(源头② / 看板只在跨边界时出现)· [`learning-loop.md`](learning-loop.md)(reflux v2)。
- ADR 0011(persona/失明)· 0013(work-mode)· 0020(交互面落手,superseded 核心并入)· 0021(reflux)· 0004(project resolver)·
  **0029(三层纵切 + 两 persona 焊点 + recall_board 失明守卫,本节 §9/§10 的决策档)**。

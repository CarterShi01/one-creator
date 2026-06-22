---
id: "0039"
title: "每项目资产中心化:脑侧 projects/<slug>/ 权威 + 统一 .oc/ slug 锚 + 手侧物化(扛跨机 + 非 git)"
status: proposed
date: 2026-06-22
deciders: [founder, architect]
tags: [per-project, centralization, slug-anchor, squad, lifecycle, cross-machine, non-git, brain-as-source-of-truth, materialization, glue-only]
decision: "把所有'每项目资产'统一成一个中心化模式,沿用 memory.md 已验证的'脑侧按 slug 存、手经 brain-mcp 取'范式:① 脑侧权威 = `hermes-home/projects/<slug>/`,放 project.yaml(身份)+ memory.md(项目记忆)+ squad.yaml(★本项目开了哪些角色/能力),随 hermes-home 自身 git 备份(不碰项目 git);② 项目侧只留一个免 git 的 slug 锚 `.oc/`(一行 = slug),吸收并取代旧 `.oc-project` 单行文件 + 远程壳 `.oc/project.yaml` 两套写法,本地/远程统一;③ 手侧物化 = 一次性可弃副本,SessionStart 钩子读 `.oc/` 拿 slug → brain-mcp 按 slug 拉 squad → 物化角色/能力到平台原生可见位;④ enable/disable = brain-mcp 意图写脑侧 squad.yaml + 本地物化,'写进脑'即当场持久 + 跨机可见,故删掉 `/team save` 与押项目 git 的 `.oc/squad.yaml`;⑤ session 断/手重启/换机均可恢复(真相在脑、按 slug 拉);脑暂不可达时降级到手侧上次落盘的物化副本,不裸奔;⑥ 取代 ADR 0024 的 roster `project:` 标签 + repo `.claude/` 每项目能力路线(那条押在项目 git + 同机假设上,跨机/非 git 不成立)。全程 glue-only:推广现成 memory.md 模式,不造新基建。"
why: "设计 /team 本地 squad 的持久化(ADR 0038)时,我先后提过押在项目 git 的 `.oc/squad.yaml`、复用 ADR 0024 的 roster `project:` 标签 + repo `.claude/`。两者都被两个硬约束打穿:(a) 执行手与 OC 脑不一定同机 —— 手读不到脑机上的 `hermes-home/projects/<slug>/` 文件,只能经 brain-mcp 走网络;(b) 执行手管理的项目不一定是 git 仓库 —— 'repo `.claude/` 随 git travel'、'`/team save` commit travel' 全不成立。同时现状里几个'很像的东西'各行其是:脑侧 `projects/<slug>/`(权威记录)、repo 里 `.oc-project`(单行 slug 锚)、远程壳 `.oc/project.yaml`(另一套 slug 锚)—— 职责相近却三套写法。正确范式我们其实已为'项目维度记忆'写过(memory.md:脑侧按 slug 存、手经 brain-mcp 取),它天然扛跨机、与项目是否 git 无关。把这个范式推广到全部每项目资产,既消解两约束,又把三套相近写法归并:脑侧一个目录装身份/记忆/squad,项目侧一个 `.oc/` 只放 slug 锚,手侧物化一律可弃。"
design_refs: ["command-surface", "system-model"]
superseded_by: null
depends_on: ["0004", "0038"]
related_to: ["0005", "0007", "0013", "0021", "0024", "0037"]
---

# 0039. 每项目资产中心化:脑侧权威 + 统一 .oc/ slug 锚 + 手侧物化

> **一句话(Y-statement)**:在"为 ADR 0038 的本地 squad 设计持久化、但执行手与 OC 脑不一定同机、执行手管理的项目不一定是 git"的 context 下,面对"押项目 git 的 `.oc/squad.yaml` 与复用 0024 的 repo `.claude/` 都被跨机+非 git 打穿、且现状脑侧 `projects/<slug>/`·repo `.oc-project`·远程壳 `.oc/project.yaml` 三套相近写法各行其是"的题,我们决定**把所有每项目资产统一成'脑侧按 slug 存(权威)+ 项目侧只留免 git 的 `.oc/` slug 锚 + 手侧经 brain-mcp 物化可弃副本',推广 memory.md 已验证的范式,squad 落 `hermes-home/projects/<slug>/squad.yaml`**,放弃"押项目 git / 同机直读文件 / 三套 slug 锚写法",以达成**跨机无关 · 与项目是否 git 无关 · session 断可按 slug 恢复 · 三套相近写法归并一个一致模式**,接受**'恢复依赖脑可达(降级到手侧落盘副本)'与'一次性迁移 `.oc-project`→`.oc/`'的成本**,且**glue-only**(复用现成 memory.md 模式与 projects 目录,不造新基建;取代 0024 的 roster `project:` 标签/repo `.claude/` 路线)。

## 心智模型(本 ADR 确立)

**脑持有真相(按 slug)· 手只物化 · 项目侧只留一个免 git 的 slug 锚。**

> 🔧 **2026-06-22 修订(ADR 0041)**:本 ADR 说"`.oc/` 只放 slug 锚"。ADR 0041 把 `.oc/` 扩成**项目本地 OC 缓存** —— 除锚外还放 `squad.json` / `team.json`(从脑物化的**可弃缓存**,门/咨询优先读、丢了从脑重生成)。**不违反本 ADR 的"不押 travel truth"**:缓存不权威、不 travel,真相仍在脑侧 `projects/<slug>/`。下文"只放锚"应读作"锚 + 可弃缓存"。

这正是"项目维度记忆"(`memory.md`)已经在用的范式 —— 脑侧按 slug 存、手经 brain-mcp 取。本 ADR 把它**从记忆一类推广到全部每项目资产**(身份 / 记忆 / squad),两个硬约束随之消解。

### 三层职责

```
① 脑侧权威 — hermes-home/projects/<slug>/        唯一真相,随 hermes-home 自身 git 备份到 notebook(不碰项目 git)
     project.yaml   身份(slug · board · local_workdir · remote 标志)
     memory.md      项目维度记忆(brain-mcp 按 slug 读写)
     squad.yaml  ★  本项目开了哪些角色/能力(enable/disable 的真相)        ← 新增,与上两者同套路

② 项目侧锚点 — <项目目录>/.oc/                    只放 slug 指针;纯文件、免 git、跨机无关
     .oc/project    一行 = slug(本地/远程统一;吸收并取代旧 .oc-project 文件 + 远程壳 .oc/project.yaml)

③ 手侧物化 — ~/.claude/… 或平台原生位             一次性、可弃,每 session 重建,不是真相
     SessionStart 钩子:读 .oc/ 拿 slug → brain-mcp 按 slug 拉 squad → 物化角色/能力到可见位
```

## 决策细节

### 1. 脑侧权威:`hermes-home/projects/<slug>/`(推广 memory.md 范式)
- 新增 `squad.yaml`,与现有 `project.yaml`(身份)、`memory.md`(项目记忆)同处,**同一套路**:脑侧存、按 slug、随 hermes-home 自身 git 备份(notebook 私有 repo),**与项目本身是否 git 无关**。
- 它是 enable/disable 的**唯一真相**:本项目开了哪些角色 + 哪些能力。
- 手**永远不直接读这些文件**(可能跨机)——只经 brain-mcp 按 slug 取(和 memory.md 一致)。

### 2. 项目侧锚点:统一成 `.oc/`(免 git slug 锚)
- 项目侧只需回答一件事:"我在哪个项目"(slug),好让手知道去脑里取哪条记录。这只需要一个**一行 slug 指针**,**不需要项目是 git 仓库**。
- 归并现状两套写法:旧 `.oc-project`(repo 单行文件)+ 远程壳 `.oc/project.yaml` → **统一为 `.oc/project`**(本地、远程同款)。`.oc/` 已在远程壳里存在,扩成通用约定。
- 解析优先级沿用 ADR 0004(中心 registry > `.oc/` 锚 > remote > basename),只是把锚的物理写法统一。
- **不在 `.oc/` 放任何需 travel 的状态**(squad/memory 都在脑侧)——避免押在可能非 git 的项目目录上。

### 3. 手侧物化:一次性可弃 + SessionStart 按 slug
- SessionStart 钩子(复用现成 `oc-equip-init` 系):读 `.oc/` 拿 slug(纯本地,无网络)→ brain-mcp 按 slug 拉 squad → 把 enabled 的角色/能力物化到平台原生可见位(CC=`~/.claude/agents`/`skills`/`.mcp`;Codex=`AGENTS.md`/… 各 adapter)。
- 物化副本**不是真相**,每 session 可从脑重建;手侧不持有权威态。

### 4. enable/disable:写脑即持久 + 跨机可见(删 /team save)
- `/team enable|disable <资源>` = brain-mcp 意图(hand 面可调,squad 管理是手的日常)写 `projects/<slug>/squad.yaml` + 本地物化。
- **"写进脑"= 当场持久 + 任何手按同一 slug 都可见**,因此:
  - **删 `/team save`**(不再有"本地 vs 共享"两态;写脑即两者皆得)。
  - **删押项目 git 的 `.oc/squad.yaml`**(ADR 0038 早期版,本约束下作废)。

### 5. 恢复 + 降级(中心化的 payoff)
- **session 断 / 手重启 / 换机** → 恢复:真相在脑、按 slug 一拉就回来(相对"session-local 状态断了即丢"的根本改进)。
- **双保险**:手侧上次物化副本是落盘文件,session 断了本就还在;脑拉只是重新对齐(同步改动 / 本地被清时重建)。
- **降级**:恢复依赖脑可达(brain-mcp)。脑暂不可达 → 用手侧上次落盘的物化副本继续干,等脑回来再对齐,**不裸奔**。

### 6. 取代 ADR 0024 的每项目能力路线
- 0024(及其 2026-06-16 修订)的"roster `project:` 标签 + repo `.claude/skills`/`.mcp.json` + 项目感知 apply.sh"**押在项目 git + 手脑同机假设**上,本 ADR 两约束下不成立 → **由本 ADR 的脑侧 squad.yaml 取代**。
- "本项目开了谁/什么"的真相从 roster `project:` 标签迁到 `projects/<slug>/squad.yaml`(运行态、按 slug、brain-mcp 读写);roster 回归"队伍池子的能力真相"单一职责(谁存在 + 描述),不再兼管"哪个项目部署谁"。

## 扛两约束(对照)
| 约束 | 旧方案为何破 | 本 ADR 为何成立 |
|---|---|---|
| **手 ≠ 脑同机** | 手读不到脑机上的 projects/<slug>/ 文件 | 手↔脑只经 brain-mcp 按 slug 取(同 memory.md) |
| **项目非 git** | repo `.claude/` / `/team save` commit / `.oc/squad.yaml` 都靠项目 git | squad 真相在脑(随 hermes-home git);`.oc/` 锚是纯文件,免 git |
| **三套相近写法** | projects/<slug>/ + `.oc-project` + 远程壳 `.oc/project.yaml` 各行其是 | 脑侧一个目录(身份/记忆/squad)+ 项目侧一个 `.oc/` 锚,归并 |

## 边界与不变式
- **真相只在脑(按 slug)**:手侧任何 `~/.claude/…` 都是可弃物化,不得当真相源回读/回写权威态。
- **项目侧 `.oc/` 只放 slug 锚**:不放 squad/memory/任何需 travel 的状态(防押非 git 项目目录)。
- **squad 是运行态、不进 as-code roster**:`roster.yaml` = 队伍池子真相(谁存在 + 描述);`squad.yaml` = 这项目开了谁(脑侧、按 slug)。
- **跨机一律经 brain-mcp**:不假设手能直读脑侧文件系统。
- **降级不致命但不静默**:脑不可达时用落盘副本继续,且应提示"未与脑对齐"。

## 与 ADR 0038 的关系
- **0038** 定**手侧命令面**(/team↔/work 切分、enable/disable 语义、本地/看板两模式)。
- **0039(本)** 定这些命令背后**每项目资产的持久化/生命周期**(脑侧权威 + slug 锚 + 物化)。
- 0038 的持久化节(§5.1)以本 ADR 为准:删 `.oc/squad.yaml` 与 `/team save`,改为脑侧 `projects/<slug>/squad.yaml` + brain-mcp 读写。

## 落地阶段
1. brain-mcp 加 `squad_get(slug)` / `squad_set(slug, …)` 意图(hand 面),读写 `projects/<slug>/squad.yaml`。
2. `.oc/` 锚:`projects_sync.py` / 项目初始化写 `.oc/project`(slug);`project.py` 解析吸收旧 `.oc-project` 文件(兼容读、新写 `.oc/`)。
3. SessionStart 物化钩子:`.oc/`→slug→`squad_get`→物化(各平台 adapter)。
4. `/team enable|disable` 接 `squad_set` + 本地物化;删 `/team save`。
5. 取代 0024:roster 去 `project:` 部署语义(或保留为"默认 squad 模板"过渡),apply.sh 物化改由 squad 驱动。
6. 降级:脑不可达时用落盘副本 + 提示。
7. ADR 0038 §5.1 + command-surface.md §4.1 改指本 ADR;收口验证(断 session 恢复、跨机一致、非 git 项目可用)。

## 证据(file:line)
- `hermes-home/projects/README.md`:projects/<slug>/ = 脑侧每项目之家(project.yaml + memory.md);远程壳含 `.oc/project.yaml` + `REMOTE-PROJECT.md`。
- `hermes-home/projects/<slug>/project.yaml`:身份记录(slug/board/local_workdir/remote)。
- `brain-mcp/project.py:74-82`:`.oc-project` 单行 marker 解析(本 ADR 统一到 `.oc/`)。
- `brain-mcp/project.py:36-48,112`:中心 registry > marker > remote > basename(ADR 0004)。
- `brain-mcp/projects_sync.py`:远程壳建 `.oc/project.yaml`(本 ADR 据此统一 `.oc/`)。
- memory.md 读写链(brain-mcp memory_tools,按 slug):本 ADR 推广的范式样板。
- `docs/adr/0024-...md`:被本 ADR 取代的每项目能力路线(roster `project:` 标签 / repo `.claude/`)。

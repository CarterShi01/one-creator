# Activity —— infra 的实测孪生：运行时全景 + 存量 Session 入口 · 详细规格 + 实施计划

> **这份文档给谁**：一个**逐步照做、不做设计判断**的实现者。按 §5 的阶段顺序做，
> **只实现本文写死的东西**；遇到本文没规定的设计选择，**停下来回问，不要自己发明**。
>
> **原始意图来源**：[`docs/research/runtime-panorama-original-idea.md`](../research/runtime-panorama-original-idea.md) §1（运行时全景图）与 §2（从存量 Agent Session
> 建立 OC 入口）。本文是这两条想法的落地形态，**不覆盖** §3（Project 组件化）。
>
> **状态**：**已落地**（P0–P6 全部完成）。现状看
> [`docs/design/6-infra/activity.md`](../design/6-infra/activity.md)，那里是唯一真相源；
> 本文保留下来只为记录当初的推理与实现过程中被现实推翻的地方（见 §11）。
> 这里的“已落地”只指 Activity 的机器观测、Session metadata inventory 与候选发现。
> 原始意图 §2 中“站在当前目录，以该 Project 为轴理解存量 Session，经 review 后补建
> 结构化事实”并未由 Activity 完成；Project Adoption 的窄设计又已被
> [`Agent Source Reconciliation`](agent-source-reconciliation-terminal-spec-and-plan.md) 收口为全来源、全范围
> 共用的持续对账链。Activity 继续只做 metadata 发现和 freshness，不读取正文、不推进 Coverage、
> 不代表完整同步流程。
>
> **前置**：无。不依赖任何未落地的 brief，全部改动都是加法 + 一次可回滚的表迁移。

---

## 0. 三条不可破的法则

1. **观测永不成为权威。**
   卡的 ready/blocked/done 在 Backlog，租约在 `work_lease`，项目声明在 `project/core/`。
   这里存的每一行都是**某台机在某个时刻自报的一次观测**。
   **陈旧 = 未知，不是"离线"，更不是"它没在干活"** —— 这条已经写在
   `brain-mcp/kernel/oc_store.py:186` 的表注释里，本域继承它。

2. **只提议，不落盘。**
   扫描出来的东西**永远只是候选**。创建 Project / Goal / WorkItem 仍然走各自公民
   `explicit-human-confirmation` 的写口。本域**没有任何创建业务对象的操作**，
   一个都不加。先例：`project-intent` 的 `dream` 只提议不写（
   [`docs/design/2-citizens/project-intent.md`](../design/2-citizens/project-intent.md)）。

3. **会话正文不进 OC。**
   探针只读元数据（cwd、时间、条数、引擎版本）。早期为候选目录设计的 `head_line` 例外已被
   Project Adoption 终局设计废止：后台 Activity 对未接入目录也不读取、传输或保存任何正文。

---

## 1. 定位

### 1.1 一句话

> **`infra/` 拥有"期望：有哪些机器、哪些席位"；`activity/` 拥有"实测：这些席位此刻和最近在干什么"。**
> 同一套节点词汇（machine / hand），一个是声明，一个是观测。

### 1.2 为什么是这个位置（三条判据，按硬度排）

**判据一（硬约束）：所有者必须坐在依赖链的下游。**
在场数据今天已经有两个消费者：3-control 的派卡预过滤（`brain-mcp/domains/work/runner_routing.py:50`）
和 5-surfaces 的座舱。OC 的层间依赖是严格单向的——`brain-mcp` 大量 import 公民
（`brain-mcp/usecases/accept_work.py:16`、`brain-mcp/app/action_session.py:8`），
但**从不 import `distribution`**（已 grep 核实，零命中）。
所以只要把它定位成"distribution 那样的第 4 层"，第 3 层就必须反向依赖它，
连组装根 `brain-mcp/app/wiring.py` 都得往上 import。**这不是审美，是会真的坏掉的东西。**

**判据二：它不拥有业务事实。**
project 拥有一条线，workitem 拥有"做完没有"，memory 拥有长期事实。
"我的 `codex-windows-dev` 席位 30 秒前还活着"不是业务事实，是**系统对自己现实的一次观测**。
所以它不进 `2-citizens` 的正文名单。

**判据三：这个物种已经有先例。**
[`docs/design/2-citizens/citizens.md`](../design/2-citizens/citizens.md) 明写：
「`infra` 的形态与其余八个差别较大（只读、图结构、零写口），**单独成枝**」。
也就是说 OC 早就承认了这种存在：**机械上是公民（发布一份 DomainSurface，所以谁都查得到），
但物种不同，文档上归自己那一枝。** `activity/` 照抄这个形状。

### 1.3 为什么不塞进 `infra/` 目录里

`infra/` 的定义性约束是**零写口 + 纯声明 + "这里的东西都有别的权威"**
（[`docs/design/6-infra/infra.md`](../design/6-infra/infra.md)）。观测有真写入（探针打点）、
有保留期、有陈旧度。混进去会毁掉 infra 现在最值钱的那条清晰性——
**"没有断言 = 没人看着"，缺口可以被数出来**。

所以：**与 `infra/` 并列的仓根一级目录，同属 6-infra 这一枝，不是它的子目录。**

### 1.4 为什么不扩 `runner/`

仓里有一条现成的先例：Runner 往 `run_event` 写事件，但那张表归 work 拥有
（`brain-mcp/domains/work/run_outbox.py:1`）。**Runner 是发射者，不是所有者。**

而且扩 runner 会立刻撞上一个具体的坏结果：交互手（人在开的 Claude Code / Codex）
**永远不会跑 runner**。把在场的家安在 runner 里，等于要求"想被看见就得装个 slave 执行器"，
这会把全景里最重要的那一半——创始人自己的日常活动——永久排除在外。

### 1.5 反目标（写死，实现者不得越界）

- ❌ 不是第二个任务队列，不做调度、不做派卡决策（那仍是 `work_lease` + `runner_routing`）
- ❌ 不做 Card 状态机的第二份（Backlog 仍是唯一权威）
- ❌ 不自动创建任何业务对象
- ❌ 不做会话正文的检索、摘要、embedding、回流
- ❌ 不做跨机文件同步、不搬运任何凭证
- ❌ 不改 `infra/` 里的任何一行声明

---

## 2. 事实模型

### 2.1 三张表

全部住中央对象库 `storage://oc.object-db`（`storage/core/layout.yaml:39`），
schema 落在 `brain-mcp/kernel/object_store.py:25` 的 `SCHEMA_SQL`——
那里是**唯一权威 schema**；`brain-mcp/kernel/oc_store.py` 是兼容门面
（见其文件头），只在隔离测试里用到它自己那份旧 schema。

#### A. `agent_node` —— 在场（现在时）

由 `runner_node`（`brain-mcp/kernel/object_store.py:201`，语义注释在
`brain-mcp/kernel/oc_store.py:186`）泛化而来。

```sql
CREATE TABLE IF NOT EXISTS agent_node (
  owner_ref    TEXT    NOT NULL DEFAULT 'principal://founder',
  node_id      TEXT    NOT NULL,
  kind         TEXT    NOT NULL DEFAULT 'runner',   -- runner | interactive
  driver       TEXT    NOT NULL DEFAULT '',
  executor     TEXT    NOT NULL DEFAULT '',
  hand_ref     TEXT    NOT NULL DEFAULT '',         -- → infra/core/hands.yaml
  machine_ref  TEXT    NOT NULL DEFAULT '',         -- → infra/core/machines.yaml
  projects     TEXT    NOT NULL DEFAULT '[]',       -- runner：我被允许领哪些项目
  project      TEXT    NOT NULL DEFAULT '',         -- interactive：此刻在哪个项目
  capacity     INTEGER NOT NULL DEFAULT 0,
  active       INTEGER NOT NULL DEFAULT 0,
  health       TEXT    NOT NULL DEFAULT 'unknown',  -- ok | degraded | blocked | unknown
  renew_errors INTEGER NOT NULL DEFAULT 0,
  last_error   TEXT    NOT NULL DEFAULT '',
  doc          TEXT    NOT NULL DEFAULT '{}',
  last_seen    REAL    NOT NULL,                    -- epoch 秒，REAL，不是 TEXT
  updated_at   TEXT    NOT NULL,
  PRIMARY KEY (owner_ref, node_id)
);
CREATE INDEX IF NOT EXISTS ix_agent_node_seen ON agent_node(owner_ref, last_seen DESC);
CREATE INDEX IF NOT EXISTS ix_agent_node_kind ON agent_node(owner_ref, kind, last_seen DESC);
```

**必须守住的两处：**

- `last_seen` 是 **REAL（epoch 秒）不是 TEXT**。原表注释记过这个坑：SQLite 的列类型亲和性
  会把浮点静默转成字符串，读回来做算术抛 TypeError，最后表现成"莫名其妙一张卡都不派"。
- **`projects` 和 `project` 是两个意思，永远不许合并。**
  `projects` 是 runner 的**允许清单**（`runner_routing._project_allowed` 读它，
  `brain-mcp/domains/work/runner_routing.py:29`）；`project` 是交互席位**此刻实际在哪**。
  把前者读成"正在做什么"是这份数据最容易犯的错。

**结构性保证：交互行永远不可被调度。**
`_schedulable`（`brain-mcp/domains/work/runner_routing.py:35`）要求 `capacity > active`，
而交互行恒为 `capacity = 0` ⇒ 恒为 False。P1 另加一道显式 `kind == "runner"` 前置过滤，
两层都要有（fail-closed，一条规则两处实现在这里是刻意的冗余，因为漏了会派错手）。

#### B. `activity_sighting` —— 会话痕迹（过去时）

```sql
CREATE TABLE IF NOT EXISTS activity_sighting (
  owner_ref   TEXT    NOT NULL DEFAULT 'principal://founder',
  machine_ref TEXT    NOT NULL DEFAULT '',
  session_id  TEXT    NOT NULL,
  engine      TEXT    NOT NULL,                     -- claude-code | codex
  cwd         TEXT    NOT NULL,
  repo_root   TEXT    NOT NULL DEFAULT '',          -- git toplevel，取不到则等于 cwd
  git_branch  TEXT    NOT NULL DEFAULT '',
  project     TEXT    NOT NULL DEFAULT '',          -- .oc/project 锚；空 = 未接入
  first_at    TEXT    NOT NULL,
  last_at     TEXT    NOT NULL,
  turns       INTEGER NOT NULL DEFAULT 0,
  size_bytes  INTEGER NOT NULL DEFAULT 0,
  scanned_at  TEXT    NOT NULL,
  PRIMARY KEY (owner_ref, machine_ref, session_id)
);
CREATE INDEX IF NOT EXISTS ix_sighting_root ON activity_sighting(owner_ref, repo_root, last_at DESC);
CREATE INDEX IF NOT EXISTS ix_sighting_seen ON activity_sighting(owner_ref, last_at DESC);
```

#### C. `activity_dismissal` —— 我看过并拒绝了这个目录

```sql
CREATE TABLE IF NOT EXISTS activity_dismissal (
  owner_ref   TEXT NOT NULL DEFAULT 'principal://founder',
  machine_ref TEXT NOT NULL DEFAULT '',
  repo_root   TEXT NOT NULL,
  reason      TEXT NOT NULL DEFAULT '',
  at          TEXT NOT NULL,
  PRIMARY KEY (owner_ref, machine_ref, repo_root)
);
```

**这张表是本域存在的独立理由之一。** 没有它，定期扫描每跑一次就把同一批存量目录
重新问你一遍；而它又不属于任何业务公民——那些目录**还不是**项目。

### 2.2 两个派生读面（不落盘，纯算）

**`panorama`** —— 「谁 · 在哪里 · 干什么」的一行一节点：

| 列 | 来源 | 权威 |
|---|---|---|
| machine | `agent_node.machine_ref` → `infra/core/machines.yaml` | infra |
| hand / seat | `agent_node.hand_ref` → `infra/core/hands.yaml` | infra |
| kind / health / 空闲忙 | `agent_node` | activity |
| 此刻的卡 | `work_lease` + `runner_execution` | work |
| 卡属于哪个 project | `workitem` 表 | workitem |
| 怎么干（role） | `team_tools.role_placements`（`brain-mcp/domains/team/team_tools.py:365`） | team |
| 最近活动 | `activity_sighting` | activity |

**只 join、不抄。** 除 `agent_node` 与 `activity_sighting` 外，其余列一律现读现算，
本域不缓存任何别人的字段——先例是 `infra/api.py:502` 的 `edges()`：真相仍在各表，边是算出来的。

**`candidates`** —— 存量入口，是一次**差集**：

```
观测到有活动的 repo_root
  − 有 .oc/project 锚的（project != ''）
  − activity_dismissal 里的
  = 候选
```

这正是 infra 那一枝已有的惯用法：`infra/core/procedures.yaml` 的
**`produces` 减去现状 = 你还差什么**。换一组集合而已，不发明新范式。

### 2.3 不变式（`activity-ops/` 逐条守）

| # | 不变式 | 违反后果 |
|---|---|---|
| I1 | 任何读面都不返回 `last_seen` 之外的时效判断；陈旧一律标 `unknown` | 把"没心跳"读成"没在干活" |
| I2 | `kind='interactive'` 的行 `capacity` 恒为 0 | 派卡派到人正在用的会话上 |
| I3 | 本域零业务写口：surface 里不得出现创建 project/goal/workitem 的操作 | 扫描自动建对象 |
| I4 | `project` 字段只能来自 `.oc/project` 锚，禁止目录名/git remote 猜测 | 绑错项目（`oc_project.py:5` 已写死这条纪律） |
| I5 | 所有 sighting schema/payload 都不允许 Session 正文字段 | 正文泄进后台观测链 |
| I6 | 所有读写带 `owner_ref` 谓词 | 跨 principal 泄漏 |
| I7 | 探针失败必须静默退出 0，不得阻断会话、不得往 agent 上下文打印一个字 | 观测把干活的手弄坏 |

---

## 3. 代码落点

### 3.1 新目录（四抽屉分法照抄既有公民：这个工具做不做判断）

```
activity/
  __init__.py
  model.py              Node / Sighting / Dismissal —— Citizen 子类，字段约束与不变量
  manager.py            ActivityManager：一个 @compile 查询口 + 三个写口（见 §3.2）
  api.py                唯一读门：跨表 join 与校验，被 manager 与 brain-mcp 适配器共用
  core/
    scan.yaml           人写的慢变声明：扫哪些 session 根、忽略哪些路径、保留期(90 天)、
                        在线阈值、candidate 最小活跃度（不含任何正文采集开关）
  probe/
    __main__.py         机器侧入口（stdlib-only），子命令：beat / scan / once
    sessions_cc.py      Claude Code 会话读取器
    sessions_codex.py   Codex 会话读取器
    anchor.py           薄封装 distribution/lifecycle/policy/oc_project.py
  views/
    gen_panorama.py     纯派生：全景一页（离线可跑，给 CI 和 doctor 用）
  governance/
    doctor.py           要判断：声明了却从不心跳的席位 / 心跳来自未声明的席位 / 候选积压
  activity-ops/
    validate.py             声明本身合不合法（机械契约）
    selftest_presence.py    在场：陈旧判定、kind 隔离、owner 隔离
    selftest_sightings.py   扫描：两种格式解析、锚归属、正文零字段
    selftest_candidates.py  差集：dismissal 生效、去重、排序
    selftest_query.py       查询口的红绿例
```

### 3.2 发布的面（DomainSurface）

| 操作 | 装饰器 | approval | 谁调 |
|---|---|---|---|
| `activity_beat` | `@write(mode="upsert")` | `authenticated-principal` | 机器侧探针 / Runner |
| `activity_sight` | `@append` | `authenticated-principal` | 机器侧探针 |
| `activity_dismiss` | `@write` | `authenticated-principal` | 人（座舱） |
| `activity_query` | `@compile()` | `none` | 手 / 座舱 / panel |

**一个 `@compile` 而不是 N 个 `@read`** —— 判据抄 `infra/manager.py:8` 那段：
读面是图、类型还在长、常驻成本按入口数算。`activity_query` 无参 = 全景总览，
`view="panorama"|"candidates"|"node"` 下钻，绝不按类型爆一堆工具。

### 3.3 既有模块的接线点（全部是加法）

| 文件 | 改什么 | 阶段 |
|---|---|---|
| `brain-mcp/kernel/object_store.py:25` | 加三张表；`TABLES`（:236）补三项；`SCHEMA_VERSION`（:19）2→3，迁移加法段 | P0 |
| `brain-mcp/kernel/oc_store.py:49` | 兼容 schema 同步加表（仅供隔离测试） | P0 |
| `domain/compiler/discover.py:9` | `DOMAIN_DIRS` + `"activity"`；`MANAGERS` 加映射 | P0 |
| `brain-mcp/domains/activity/` | 新建：`presence.py`（自 `domains/work/runner_node.py` 迁入）+ `sightings.py` | P1 |
| `brain-mcp/domains/work/runner_routing.py:15` | `PortSet` 加 `presence=`，`register_presence(fn)`；`_schedulable` 加 `kind=='runner'` | P1 |
| `brain-mcp/app/wiring.py:65` | 旁边加一行 `runner_routing.register_presence(activity.list_nodes)` | P1 |
| `brain-mcp/app/activity_api.py` | 新建；用 `citizen_reflect` 注册，形状抄 `app/architecture_api.py:32` | P1 |
| `brain-mcp/kernel/boundary/persona.py:53` | 新增 `ACTIVITY_PROBE = {"activity_beat","activity_sight"}` 并入手面；`ARCHITECTURE`（:94）加 `activity_query` | P1 |
| `brain-mcp/app/work_api.py:537` | `work_runner_heartbeat` 改为转发到 `activity_beat` 的别名，保留一个 release | P1 |
| `brain-mcp/app/adapters/runners.py:6` | 改读 `agent_node`，返回结构不变 | P3 |
| `brain-mcp/kernel/boundary/egress.py:290` | `runner_nodes` 白名单补 `kind`/`machine_ref`/`project` 三字段 | P3 |
| `brain-mcp/app/snapshot.py:276` | 复用既有 `runners` 段，另加 `activity` 段（候选计数 + 全景行） | P3/P4 |
| `cockpit/contract/snapshot.ts:54` | 类型补字段 + 新增 `activity` 段 | P3 |
| `cockpit/web/src/components/infra/` | 全景表：**不新增 nav key**，作为基础设施页的第二块 | P3 |
| `distribution/cli/oc:406` | 抄 `cmd_runner_install` 加 `cmd_activity_install`；顶部用法注释同步 | P2 |
| `distribution/lifecycle/claude_code/session-start.sh` | 在 gate-B **之前**加一次 fire-and-forget beat | P2 |
| `distribution/lifecycle/codex/session-start.sh` | 同上 | P2 |
| `infra/core/components.yaml` | 声明 `activity-probe` 组件 + 一条 expectation | P5 |

**注意 `brain-mcp/app/snapshot.py` 已经有 `runners` 段**（:276 采集、:341 过白名单、
:407 在段名单里），`cockpit/contract/snapshot.ts:54` 也已有 `BrainRunnerNode[]`——
**后端整条路早就通了，只有前端从来没渲染过**（前端 grep `runner_node` 零命中）。
P3 因此比看上去小得多。

---

## 4. 机器侧探针

### 4.1 装在哪

**不新造安装通道。** `oc` 已经是每台机上唯一要碰的命令（`distribution/cli/oc`），
它是个哑客户端：`oc run` 薄转发给 `~/.oc/runner/oc_runner.py`，逻辑全在 Python 侧。
探针照抄这个形状：

```
oc activity install     # 抄 cmd_runner_install（:406）：拉 bundle → 校验 → apply 到 ~/.oc/activity
oc activity beat        # 打一次在场（幂等、亚秒、失败静默）
oc activity scan        # 扫一次会话痕迹
oc activity status      # 本机自检：读到几个会话根、上次成功回传时间
```

安装默认**不启用定时**，与 Runner 同一条纪律（"默认 enabled:false，不随 join 偷装"）。

### 4.2 在场心跳的三个触发点

| 触发点 | 打什么 | 节流 |
|---|---|---|
| Runner 主循环 | 现状不变（`runner/oc_runner/cli.py:389`），只改调用的工具名 | 每轮 |
| 手的 SessionStart hook | `kind=interactive`，带 `.oc/project` 锚解析出的 slug | 无（会话级） |
| 手的会话中周期打点 | 同上，刷新 `last_seen` | **≥60s**，靠 `~/.oc/activity/.beat-stamp` 文件戳 |

`ONLINE_SECONDS` 现为 90（`brain-mcp/domains/work/runner_node.py:17`）。交互席位另给一档
更宽的阈值（默认 300s，写在 `activity/core/scan.yaml`）——人会离开键盘去开会，
按 Runner 的 90 秒判它"掉线"是误报。

**session-start hook 的一个陷阱**：现有脚本第 11-17 行的 gate-B 在"board 没活卡"时
`exit 0` 静默退出。**beat 必须打在这个 gate 之前**，否则最该被看见的那类会话
（正在探索、还没有卡）恰好永远不上报。

### 4.3 会话扫描：读什么、不读什么

**实测数据（本机，2026-08-18）**：Claude Code 侧 `~/.claude/projects/` 下 **211 个 `.jsonl`、
共 122 MB**；Codex 侧 `~/.codex/sessions/<年>/<月>/<日>/rollout-*.jsonl`。

**所以硬性成本约束：单个会话文件只读首若干行 + 尾若干行 + `stat`，绝不整文件读。**

两种格式（均已实测确认）：

- **Claude Code**：JSONL，`type:"user"` 的记录携带 `cwd` / `gitBranch` / `sessionId` /
  `timestamp` / `version` / `entrypoint` / `origin.kind`。
  **目录名（`-home-claude-user-workspace-one-creator`）是有损编码，一律不解析**——
  只从记录里的 `cwd` 取。
- **Codex**：JSONL 首行 `type:"session_meta"`，`payload` 里有 `cwd` / `id` / `timestamp` /
  `originator` / `cli_version`。

**取这些**：`session_id` `engine` `cwd` `git_branch` `first_at` `last_at` `turns`（按记录数估）
`size_bytes`。
**不取**：任何 assistant 输出、任何工具调用、任何文件内容、任何环境变量。

**终态覆盖**：早期 `head_line` 例外已经退役。删除 `capture_head_line` 配置和 probe/DTO/store/read model
字段；candidates 只展示路径、engine、时间、turn/size 等 metadata。人需要判断目录内容时，进入目录运行
`/adopt`，由显式动作触发有界正文读取。本文后续任何 `head_line` 验收描述均按此终态替换。

### 4.4 归属判定：复用锚，零启发式

**不查 registry、不猜目录名、不看 git remote。** 直接调
`distribution/lifecycle/policy/oc_project.py:29` 的 `oc_slug(cwd)`——
这个模块已经随 distribution 装在每台机上，而且它的文件头就写死了这条纪律：
「deliberately no git-remote, basename, or parent-directory fallback: those heuristics
can bind a session to the wrong project's local state」。

判定表：

| 锚 | 归类 | 落到哪 |
|---|---|---|
| 有 `.oc/project` | 已接入项目的活动证据 | `activity_sighting.project = slug` |
| 无锚，repo_root 在 dismissal 里 | 已拒绝 | 计入统计，不进候选 |
| 无锚，活跃度 ≥ 阈值 | **候选** | candidates 读面 |
| 无锚，活跃度 < 阈值 | 噪音 | 只存 sighting，不出候选 |

活跃度阈值默认：`turns >= 10` 且 `last_at` 在 90 天内（`core/scan.yaml` 可调）。

### 4.5 失败与离线

- 回传失败 → 写 `~/.oc/activity/outbox.jsonl`（上限 5 MB，FIFO 丢最旧），下次带上
- 任何异常 → **静默 `exit 0`**（不变式 I7）
- 探针**没有** `--force`、没有交互提示、没有 stdout 输出（`status` 子命令除外）

---

## 5. 阶段计划

每阶段独立可交付、可回滚。**除非上一阶段的验收全绿，不开下一阶段。**

### P0 · 骨架与表（半天）

**做**：建 `activity/` 目录与四个抽屉；`model.py` 三个对象；`core/scan.yaml`；
三张表进 `object_store.SCHEMA_SQL` 与 `TABLES`，`SCHEMA_VERSION` 2→3（**纯加法**，
照抄 :314 起 `migrate()` 里既有的加法段写法）；`discover.py` 注册域。

**验收**
```bash
python3 activity/activity-ops/validate.py
python3 -m pytest brain-mcp/tests/selftest_object_store.py -q   # 或按仓内既有跑法
python3 brain-mcp/tests/selftest_domain_manifests.py
```
`.gen/domain-surfaces.v2.json` 重新生成后应多出 `activity` 域。

**回滚**：删目录 + 回退两处注册；表是加法，留着无害。

### P1 · 在场收口：`runner_node` → `agent_node`（一天）

**关键事实：在场数据是一次性的。** 行的寿命 ≤ 90 秒，Runner 每轮重打。
**所以不需要数据迁移**——建新表、切读写、旧表放一个 release 后删。
最坏情况是切换瞬间 ≤1 个心跳周期的"全部未知"，而 `_schedulable` 对未知一律 False（保守拒派），
不会误派。

**做**：
1. `brain-mcp/domains/activity/presence.py`：从 `domains/work/runner_node.py` 迁入
   `heartbeat` / `list_nodes`，加 `kind` / `machine_ref` / `project` 三个字段
2. `runner_kick` **留在 work 不动**——它是派卡的失效序号，属于执行面，不是观测
3. `runner_routing`：`PortSet` 加 `presence=`；`_schedulable` 首行加 `kind != "runner" → False`
4. `wiring.py:65` 旁接一行
5. `activity_api.py` + persona 两处
6. `work_runner_heartbeat` / `work_runner_nodes` 保留为别名转发（**这一版必须保留**：
   已装机的 Runner 不会同时升级）

**验收**
```bash
python3 brain-mcp/tests/selftest_runner_routing.py
python3 brain-mcp/tests/selftest_runner_node.py      # 改名后指向新模块，断言不变
python3 activity/activity-ops/selftest_presence.py
```
外加一条**新红绿例**：交互行（capacity=0, kind=interactive）在 `filter_by_placement`
下必须永远拿不到卡——两层保护各测一次。

**回滚**：`wiring.py` 那一行注掉即回到旧路径（`runner_node.py` 一个 release 内不删）。

### P2 · 交互手心跳（一天）

**做**：`activity/probe/` 的 `beat` 路径；`oc activity install|beat|status`；
两个 target 的 `session-start.sh` 在 gate 前加一次 fire-and-forget；60s 节流戳。

**验收**（人工 + 脚本各一）
```bash
oc activity beat && oc activity status        # 本机
# 脑侧：
activity_query(view="panorama")               # 应出现 kind=interactive 的自己
```
红绿例：hook 在无网络 / 脑不可达 / token 失效三种情况下**都必须 exit 0 且零输出**。

**回滚**：hook 改动是两行，直接删；探针组件 `oc activity uninstall`。

### P3 · 全景读面 + 座舱（一到两天）

**做**：`activity/api.py` 的 join；`activity_query` 的 `panorama` 视图；
`adapters/runners.py` 改读新表；`egress.py` 白名单补三字段；
`snapshot.py` 加 `activity` 段；`contract/snapshot.ts` 补类型；
座舱在**基础设施页**下加一块全景表（**不新增 nav key**，`cockpit/contract/surface.ts` 不动）。

**为什么挂在基础设施页**：与 §1.1 的定位一致（infra 的实测孪生），
且避开 `NAV_KEYS` 契约变更与"域徽章只回答有几件事需要你"的既有约束。

**验收**
```bash
python3 activity/activity-ops/selftest_query.py
curl -s localhost:<port>/cockpit/snapshot | jq '.activity, .runners'
cd cockpit/web && npm run test:e2e -- infra
```
一条**必测的负例**：`agent_node` 全空时，全景页显示"未知/没有观测"，
**不得显示成"没有任何手在跑"**（不变式 I1）。

### P4 · 会话扫描 → 候选（两天）

**做**：`sessions_cc.py` / `sessions_codex.py` / `anchor.py`；`activity_sight` 写口；
`candidates` 读面；座舱决策队列里一条一问的卡片（复用既有 `DecisionQueue`）；
`activity_dismiss`。

**验收**
```bash
oc activity scan --dry-run          # 只打印，不回传
python3 activity/activity-ops/selftest_sightings.py
python3 activity/activity-ops/selftest_candidates.py
```
红绿例要覆盖：两种真实格式各一份**离线样例**（脱敏后放 `activity-ops/fixtures/`）、
锚存在/不存在、payload/schema 对 Session 正文与 `head_line` 零字段、dismissal 生效、
同一 repo_root 多会话去重。

**人工验收**：在本机真跑一次，肉眼确认候选里**没有**已接入的项目、
**没有**任何一条会话正文越界。

### P5 · 定期化 + 体检（半天）

**做**：`oc activity scan` 挂上定时（复用既有 cron 域：
`brain-mcp/domains/schedule/cron_tools.py:318`，默认**每天一次**，不是每小时）；
`infra/core/components.yaml` 声明 `activity-probe` 组件 + 一条 expectation
（探针最近一次回传距今多久——形状抄 infra 已有的"备份最近提交多久了"那种探针）；
`activity/governance/doctor.py` 三条判断。

**验收**
```bash
python3 infra/infra-ops/validate.py
python3 infra/governance/doctor.py
python3 activity/governance/doctor.py
```

### P6 · 收口与文档（半天）

**做**：删 `brain-mcp/domains/work/runner_node.py` 与 `work_runner_*` 别名（**下一个 release 才做**）；
删 `object_store` 里的 `runner_node` 表；写设计章
`docs/design/6-infra/activity.md`；`docs/design/README.md` 索引重生成；
glossary 补 3 个词条（Agent Node / Sighting / Candidate）；本 brief 标记为已落地。

---

## 6. 迁移与兼容

| 项 | 策略 |
|---|---|
| `runner_node` 表数据 | **不迁**。寿命 ≤90s，切换代价 = 一个心跳周期的"未知"，而未知恒保守拒派 |
| 已装机的旧 Runner | `work_runner_heartbeat` 别名保留一个完整 release；`oc sync` 后自然切换 |
| `runner_kick` | 不动，留在 work 域 |
| schema 版本 | `object_store.SCHEMA_VERSION` 2→3，纯加法 `CREATE TABLE IF NOT EXISTS` |
| 回滚 | P1 前的每一步都可单独回滚；P1 靠 `wiring.py` 一行开关 |

---

## 7. 测试矩阵

| 层 | 位置 | 覆盖 |
|---|---|---|
| 机械契约 | `activity-ops/validate.py` | `core/scan.yaml` 合法性、路径闭包 |
| 单元红绿 | `activity-ops/selftest_*.py` | 四份，全部离线、零网络、零真实 session |
| 域编译 | `brain-mcp/tests/selftest_domain_manifests.py` | activity 出现在 surfaces，approval 档位正确 |
| 派卡不回归 | `brain-mcp/tests/selftest_runner_routing.py` | 交互行不可调度（两层各一例） |
| 边界 | `egress` / `persona` 既有自检 | 白名单不漏字段、探针工具不进公网 panel 面 |
| 端到端 | `e2e/` | 装探针 → beat → 全景出现 → scan → 候选出现 → dismiss → 不再出现 |

**所有测试必须离线可跑**（仓内既有纪律：默认档位不花钱）。

---

## 8. 文档与预算

`project/documents/design-budget.json`：`max_files: 32` / `max_lines: 3900`。
**实测当前 30 篇 / 2689 行 —— 还有 2 篇、1211 行余量。**

所以 `docs/design/6-infra/activity.md` **不需要合并或删除任何一篇**（我上一轮说需要，是错的）。
它按 attached 章计，上限 300 行。三条硬约束照旧：只写终态、≥3 个活代码锚点、
预算只降不升。

---

## 9. 风险与未决

| # | 风险 | 处理 |
|---|---|---|
| R1 | ~~命名~~ **已定：`activity/`**（`presence` 覆盖不了 §4.3 的过去时） | 无——目录名不再是变量，实现者按 `activity/` 建 |
| R2 | 跨机时钟漂移让 `last_seen` 失真 | 一律以**脑侧接收时刻**为准写 `last_seen`，机器自报时间只进 `doc` |
| R3 | 会话文件格式随上游版本变 | 解析失败**跳过该文件**并计数，不中止整次扫描；`status` 里报"跳过 N 个" |
| R4 | 多 principal 下 machine_ref 撞名 | 主键已含 `owner_ref`；`machine_ref` 未声明时留空并在体检里报"心跳来自未声明的席位" |
| R5 | 候选噪音淹没决策队列 | 活跃度阈值 + dismissal + 每次最多推 N 条（默认 5） |
| R6 | 探针成为新的性能负担 | 只读首尾 + `stat`；`scan` 默认每天一次；单次超 30s 自截断并报警 |

**已定（不再是变量）**：
- 目录名 `activity/`
- **sighting 保留期 90 天** —— 写进 `activity/core/scan.yaml` 的 `retention_days: 90`，
  与 §4.4 候选活跃度窗口同为 90 天（两者刻意取同一个数：过了保留期的行被删，
  候选窗口就不会去引用已经不存在的 sighting）。超期行由 `oc activity scan` 每次
  收尾时按 `owner_ref` 删除，不另起清理任务。

**未决（不阻塞 P0）**：
- 是否给交互席位也开"当前卡"列（需要手在会话里自报，本文暂不做）

---

## 10. 明确不在范围内

- `docs/research/runtime-panorama-original-idea.md` §3（Project 组件化）—— 另开一份
- 会话正文的检索/摘要/回流
- 自动创建 Project / Goal / WorkItem / Intent
- 跨机文件同步、凭证搬运
- 把 `runner/` 改造成通用 agent 管理器


---

## 11. 落地后的实况：计划哪里被现实推翻

留在这里而不是抹掉,是因为**被推翻的地方比对的地方更有信息量**。

### 真实数据推翻的两条

1. **「同一个 session_id 只出现一次」是错的。** 实测一台机 280 个会话里有 12 个横跨多个
   文件(Claude Code 会分割/续写)。原计划把它写成不变式,那会让**每一台真机的扫描全军覆没**。
   改成域侧归并:轮次与字节相加、窗口取最早到最晚、描述字段取最新那一份。
2. **噪音的量级估错了。** OC 自己的 per-card 执行副本占观测总量约九成
   (310 个文件里 300 个)。原计划的 ignore glob 还写错了路径形状。现在按实测路径写,
   并在**服务端**过滤 —— policy 只有一份定义,探针不带自己的副本。

### 与计划不同的实现选择

| 计划说 | 实际做 | 为什么 |
|---|---|---|
| 三张表(`agent_node` / `activity_sighting` / `activity_dismissal`) | 两张(`agent_node` / `machine_activity`,后者内含 sightings 与 dismissals 两个数组) | 域内核的 `@append` 语义是「往一行的数组里追加、按 identity 去重」,而 dismissal 恰好是这个形状;sightings 是整体替换,不是追加。按内核的语义切,而不是按表切 |
| 复用 Brain 侧 cron 域做定时 | 机器本地 systemd user timer(+ Windows 计划任务) | 那条 cron 跑的是脑宿主上的 agent 指令,而扫描必须发生在各自那台机上 —— 脑读不到远端机器的磁盘 |
| `oc_store.py` 兼容 schema 同步加表 | 没加 | 生产连接一律委托 `object_store`,那份旧 schema 只在显式 pin 的隔离测试里用到,而 activity 从不走它。加了是无消费者的重复 |
| 设计章预算需要合并一篇来抵 | 不需要 | 实测 30 篇 / 2689 行,上限 32 / 3900 —— 有余量 |

### 顺手修掉的既有缺陷

- **`compile-self-index.py` 扫的是 `docs/design/*.md`**,而章节早已住进按枝干分的子目录。
  它只匹配到索引/词表/模板三个文件,于是**每一个域**都报「没有设计章声明它」——
  一个自检对它要检的东西已经盲了。改成 `docs/design/*/*.md` 后那 11 条集体消失,
  露出底下 14 条真实缺口(5 个域没有语义卡等),棘轮基线随之从 19 降到 14。
- **组件打包的 applier 里硬编码了 Runner 专属的默认配置路径**。抽成共用件时改为
  `package.json` 里的声明字段;runner 的 release digest 一字未变(已核),已装机器不受影响。
- **`adapters/activity.py` 会遮蔽仓根的 `activity` 包**(brain-mcp 是扁平导入)。
  改名 `activity_panorama.py`。infra 当年栽在同一处,只能改用私有别名加载 —— 更便宜的做法是
  不制造这个碰撞。

### 留给下一个 release

- 删 `brain-mcp/domains/work/runner_node.py` 里已无人调用的部分、删 `work_runner_heartbeat` /
  `work_runner_nodes` 两个兼容别名、删两份 schema 里的 `runner_node` 表。
  **这一版必须留着**:别的机器上已装好的 Runner 不与 Brain 同步升级。
- 未决:是否给交互席位也开「当前卡」列(需要手在会话里自报,是新增协议)。

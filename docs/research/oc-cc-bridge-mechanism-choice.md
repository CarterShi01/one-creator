> ⚠️ **历史调研档(去锚定,无权威)。** 一次性调研/落地记录/被取代的旧设计;系统现状以 docs/design/ 为准。

# OC+CC 执行机制选择:bridge 占位 vs 原生自拉(以及为什么)

> 状态:架构说明 + 决策记录(2026-06-11)。把"OC 怎么把外部 Claude Code 手接到 Hermes 看板上执行"
> 这条线讲透:原生 Hermes 的团队原语 → role≡profile → delegate_task vs 看板交接 → 原生预留的
> **两个**外部执行扩展口(A 自拉 / B 占位)→ OC 为什么选 B(bridge.py)→ A/B 取舍的代码+先例判断。
>
> 真相源:`vendor/hermes-agent`(原生源码,gitignored)、`hermes-patches/0001-kanban-handoff-worker.patch`、
> `brain-mcp/bridge.py`、`team/scripts/gen-handoff-roles.py`。所有行号针对调研当时(2026-06)的 vendored 树。

---

## 0. 一页结论(TL;DR)

- **原生 Hermes 没有"团队"概念**,只有三块原语:**profile(身份)+ kanban(无角色感知的任务队列)+ delegate_task(本轮内匿名子 agent)**。OC 的 `team/roster` + catalog + governance 全是叠在它之上的。
- **role ≡ profile ≡ 看板 assignee** —— 这不是 OC 强凑的,**Hermes 原生就这么干**(assignee 经 `normalize_profile_name` 当 profile 名,dispatcher 直接 `hermes -p <assignee>`)。
- **组团队走的是看板交接(board handoff)那条线,不是 delegate_task**。delegate_task 是大脑**本轮 run 内**的临时子推理草稿纸,跟"派活给工种"无关。
- 原生预留了**两个**外部执行扩展口:**A「非 profile 通道 + 自拉」**(自带,dispatcher 跳过、外部 worker 自己 claim)和 **B「handoff 占位 spawn」**(OC 补丁,dispatcher 起一个本地非 LLM 占位进程 bridge.py 替手持有 run)。
- **OC 选 B,且这是对的**:OC 的定义性约束是"**人触发、不要常驻自治 poller**"(ADR 0009),而 A 的全部语义都**预设有一个常驻 daemon 在 poll**——这恰好是 A 唯一会断的前提。B = Temporal「异步活动完成」同款,是离线/外部执行器接有状态看板的教科书解。
- **行动建议**:别切 A;把 B 的 1-hunk no-op 补丁 **upstream 给 Hermes**,使 B 变成"官方的、免本地维护的",彻底消除"用补丁/hack"的顾虑,同时不牺牲 role≡profile 与反自治两条命脉。

---

## 1. 原生 Hermes 的"团队"原语(它本身没有 team)

原生最小单位是 **profile(身份切换,粘着的 active_profile,一次一个)**,不是多角色花名册。三块原语:

| 原语 | 是什么 | 不是什么 | 代码 |
|---|---|---|---|
| **profile** | 单 agent 的身份包(`~/.hermes/profiles/<name>/`:config.yaml/SOUL.md/.env/skills/sessions/memories/MEMORY.md) | ❌ 多角色协作 | `hermes_constants.py:43-101`、`hermes_cli/profiles.py` |
| **kanban** | 共享任务队列 + 状态机(triage→todo→ready→running→done) | ❌ 原生不感知"角色边界" | `hermes_cli/kanban_db.py` |
| **delegate_task** | 本轮 run 内 spawn 的**匿名**子 agent | ❌ 不是"派给某角色" | `tools/delegate_tool.py:1918` |

原生**没有**:角色、能力边界(owns/does_not)、跨角色路由、role-aware 看板视图。这些**全是 OC 在 `team/core/roster.yaml` + `brain-mcp/team_tools.py` 加的**。

---

## 2. role ≡ profile ≡ 看板 assignee(原生就统一)

证据(全在原生代码):
- `kanban_db.py:1986 _canonical_assignee()` → `normalize_profile_name(assignee)`:**看板 assignee 字段就是个 profile 名。**
- `kanban_db.py:2099`(报错文案):"Put toolsets in **the assignee profile's** `toolsets:` config" —— 任务该用什么工具,去 assignee profile 的配置里拿。
- `prompt_builder.py:245`(大脑系统提示):"Assign follow-up work to **the right specialist profile**."
- dispatcher 起本地 worker 时(`kanban_db.py:6494`):`profile_arg = normalize_profile_name(task.assignee)` → `hermes -p <profile_arg> chat`。

**结论**:让 OC `roster.yaml` 的 `name` 字段 **1:1 等于 profile 目录名**,你就直接骑在原生机器上(profile 切换、assignee 路由、per-profile toolsets、未来社区 profile 共享)。roster 的额外字段(owns/plugins/mcp/division)是 profile 的**超集**——加料不分叉。

> ⚠️ 结构性细节:Hermes profile 对**大脑**是"粘着单活跃"(一次一个),而 OC 要**多 role 并发**。解法:**大脑保持一个 orchestrator profile;role-profile 由"手"加载**(每只手把 config-dir 指向某 role 的 profile 去"扮演")。大脑不切进 role,而是**把卡派给** role,由一个手进程穿上这个 profile。

---

## 3. delegate_task vs 看板交接(组团队走的是后者)

原生提示明令(`prompt_builder.py:248`):"**Do not call `delegate_task` as a board substitute.** `delegate_task` is for short reasoning subtasks **inside your own run**; board tasks are for **cross-agent handoffs that outlive one API loop**."

| | **delegate_task** | **看板卡(board handoff)** |
|---|---|---|
| 比喻 | 调一个函数(临时工,当场要结果) | 贴一张工单(对口工种异步揭榜) |
| 生命周期 | 你这**一轮 run 内**,即生即灭 | **活过你这一轮**,跨进程跨时间 |
| 谁来做 | 匿名子 agent(无角色) | **specialist profile = role**(有身份) |
| context | 你**显式塞** goal+context 字符串(`delegate_tool.py:1918` 签名) | 它**读卡**(标题/正文/comments) |
| 共享你的对话? | ❌ 隔离 | ❌ 隔离(只读卡) |
| OC 里对应 | 大脑自己的内部子推理 | **roster 角色 + 手 pull+report ← 组团队主战场** |

**delegate_task 签名要点**(`delegate_tool.py:1918`):`goal / context / toolsets / role('leaf'|'orchestrator') / tasks[]`。这里的 `role` 是"能不能再往下 spawn"的**深度控制**,**不是角色名**(别和 §2 的 role 混)。有界:`max_iterations` / `max_spawn_depth`(默认 2)/ `max_concurrent_children` / 急停开关。

---

## 4. 原生预留的两个外部执行扩展口

原生 dispatcher(`kanban_db.py` 的 spawn 循环)对每张 ready 卡决定"本地 spawn LLM worker / 跳过 / 起占位"。这里有**两个**接外部执行器的口子:

### 扩展口 A:「非 profile 通道 + 自拉」(原生既有,无需补丁)
代码:`kanban_db.py:5964-5986`
```python
# assignee 指向一个 control-plane lane(如交互式 CC 终端 orion-cc)而非 Hermes profile:
if profile_exists is not None and not profile_exists(row_assignee):
    result.skipped_nonspawnable.append(row["id"])
    continue            # ← dispatcher 什么都不起,直接跳过
# 注释原文:"Those task lanes are pulled by terminals via `claim_task` directly
#            and should NEVER auto-spawn ..."
```
- assignee = 非 profile 的"通道名" → dispatcher 判 `profile_exists=False` → 归 `skipped_nonspawnable` → 跳过。
- 外部 worker **自己轮询 board、自己 `claim_task`、自己 heartbeat、自己 complete**(原语都现成,见 `assign_task`/`claim`/`heartbeat_worker`/`complete_task` 的 run-id 守卫)。**PULL 模型。**
- 卡停在 `ready` 直到有 worker 来拉;`_rule_stranded_in_ready`(`kanban_diagnostics.py:853`)在 30min 后报"无人认领"。
- **这是原生的,不是 OC 加的。**

### 扩展口 B:「handoff_worker_cmd 占位 spawn」(OC 补丁 0001)
代码:`kanban_db.py:6428 _handoff_worker_argv()` + `6608-6617`(`_default_spawn` 末尾覆盖),**两处都由 `hermes-patches/0001-kanban-handoff-worker.patch` 新增**。
```python
# _default_spawn 默认拼:hermes -p <profile> chat -q "work kanban task <id>"  (本地 LLM worker)
# 末尾:
handoff_cmd = _handoff_worker_argv(task)   # 卡是 handoff 卡(assignee in handoff_roles 或带 external-bridge skill)?
if handoff_cmd is not None:
    cmd = handoff_cmd                       # ← 把 LLM argv 整个换成 handoff 命令(bridge.py)
```
- assignee 是**真 profile** → 通过 A 的 `profile_exists` 闸 → 走到 spawn → 最后一行换成 bridge.py。
- docstring(`kanban_db.py:6439-6444`):bridge 进程 "hold the run open with periodic `heartbeat_worker` calls until the external agent **signals** it is finished, then complete/block ... **reuses the entire native worker lifecycle (claim/run-id/heartbeat/crash-detect/cancel via SIGKILL/notifier) instead of a parallel execution path**"。**PUSH/占位 模型。**
- 补丁是**外科式**的:只加 `_handoff_worker_argv` + `_default_spawn` 末尾覆盖,**没碰** A 的 `profile_exists` 跳过闸 → A 对真正的非 profile 通道照样原样工作。

---

## 5. OC 的实现 = B(bridge.py),代码闭环

- **触发开关 = roster 的 `hand` 字段**:`team/scripts/gen-handoff-roles.py` 从 roster 里 `hand != none` 的角色生成 `kanban.handoff_roles`。所以 `assignee=dev`(`hand: claude-code`)→ 落进 handoff_roles → B 触发。**roster 正确就够,无需每卡打标。**
- **占位进程 = `brain-mcp/bridge.py`**(非 LLM)。`tick()`(bridge.py:53)每拍:
  1. `kb.heartbeat_worker(conn, card, expected_run_id=run_id)` —— 心跳 + 原子占用/活性校验(False ⇒ 我的 run 被 archive/reclaim/重排 ⇒ 退出)。
  2. `K.read_signal(card, run_id)` —— 读手经 MCP 写的终态信号:done → `K.complete(expected_run_id=run_id)`;blocked → `K.block(...)`(都 run-id 守卫)。
  3. 否则 `continue` —— 继续 heartbeat 把 run 撑开,无限等。
- **wrap 点**:`brain-mcp/bridge.py:158` "Wrap native `_default_spawn`: external-bridge cards → bridge process; all else → unchanged."；`kanban_tools.py:270 BRIDGE_SKILL = "external-bridge"`。

**一句话**:OC 没 fork 执行模型、也没碰 delegate;它在原生 worker-spawn 的最后一行插了个 no-op 友好的钩子,用一个非 LLM 的 bridge 进程**占住 assignee=外部手角色的那个 worker 槽**,把"思考"外包给带外 CC 人工、靠 MCP 信号收尾,全程**复用原生 claim/run-id/heartbeat/cancel 生命周期**。替换的是 assignee→worker 这一跳,delegate 那条路原封不动。

---

## 6. A vs B:为什么 OC 选 B(代码 + 工业先例判断)

**先纠正一个常见误判**:"A 会逼你重造可靠性原语"——**不对**。claim/run-id/heartbeat/complete(run-id 守卫)都是原生的,A 的外部 worker 也能直接调。A 真正缺的不是原语,是**一个活着的进程去驱动这些原语**。

**决定性判断**:A 是普世默认,**但前提是有一个常驻 daemon 在 poll**。

工业先例(调研结论):
- **所有主流队列(Celery/Sidekiq/RQ/BullMQ/Temporal/Kafka)都是 pull(A 味)** —— 但 puller 全是**常驻、一直在线的 daemon**。pull 成为标准的隐含前提就是"有个 daemon 在跑"(根因:背压/流控,消费者按自己节奏拉)。
- **一旦没有常驻 daemon,纯 A 当场断**:卡停在 `ready`,没人 claim/heartbeat,心跳超时回收无对象(或回收一张人马上要接的卡)。
- **K8s Jobs / Airflow KubernetesExecutor 正因"无常驻 worker"而把 pull 倒成 broker-spawn(= B)**:scheduler 每任务起一个 pod。
- **人在环的教科书解就是 B**:Temporal 的 **Asynchronous Activity Completion** —— activity 返回但执行不完成,**slot 被 broker 撑开**,外部系统用 task token/signal 来 complete。**逐字就是 bridge.py。**
- **所有 Claude Code 编排项目都用 broker-spawn(B 味)**:agent-kanban(daemon 每卡 spawn worker)、Claw-Kanban(`/run` 起 CLI、exit 0 自动移卡)、ccswarm、claude-flow。**没找到任何**让人开的 CC 终端自治长轮询、自管 claim/heartbeat 的知名项目。

**对 OC 的具体判断**:

| | 扩展口 A(原生免费) | 扩展口 B(OC 补丁) |
|---|---|---|
| assignee | 非 profile 通道名(独立命名空间) | **真 profile = role** ✓ |
| **role≡profile** | ❌ 破掉 | ✓ 保住 |
| 谁驱动生命周期 | 需要**一个常驻 poller**(= 自治 daemon) | 本地 bridge 占位 + 手发一个信号 |
| 看板 API 复杂度 | 推给**每一只外部手**自管 | 收敛进 bridge,手只发 done/blocked |
| 与 ADR 0009(人触发、反自治) | ❌ 偷偷塞回常驻自治轮询器 | ✓ 一致 |
| 成本 | 无补丁,但需常驻 daemon | 1-hunk no-op 补丁 + 轻量 bridge 进程 + profile 壳须存在 |

**核心**:A 的"免费、官方点"只在**有常驻 poller**时成立;而 OC 的定义性约束(ADR 0009)恰恰是"**人触发、不要常驻自治 poller**"——这正是 A 唯一会断的前提。**"切 A 换灵活"会把你亲手砍掉的常驻自治轮询器从后门塞回来**,不是更灵活,是悄悄反转向。且 A 还牺牲 role≡profile。

---

## 7. 决策与建议

1. **保持 B(bridge)做人触发的交互式 CC 手。** 它不是 hack,是 Temporal/K8s-Job/所有 CC 编排项目对"离线/外部执行器接有状态看板"的教科书解。
2. **把 0001 补丁 upstream 给 Hermes。** 它本就按"对 stock Hermes 严格 no-op"写(`handoff_worker_cmd` 没配就 `return None`),是干净的官方扩展点候选。合进上游后,B 就**既是官方预留点、又免本地维护补丁**——彻底灭掉"用补丁/hack"的顾虑,同时不牺牲 role≡profile 与反自治。
3. **A 不是对手,是共存的备用口。** 原生 `profile_exists` 跳过闸(A)补丁没碰、仍在。**将来若真出现一个"常驻、自治、一直在线"的执行器**(如长驻 Codex daemon),它天然适合 A,直接白嫖原生跳过闸、零补丁。即"人触发手 → B;常驻自治执行器 → A",两者并存。

---

## 8. 推论与连接

- **handoff 角色的 profile 必须被物化**(`profile_exists=True`),否则卡在到达 bridge 覆盖之前就被 A 的跳过闸判成 `skipped_nonspawnable` 跳掉。→ 精修了 [lazy 物化] 的结论:**"profile 壳"(config.yaml 等)是必须在、且便宜的那部分;真正可惰性延后的是它背后的常驻服务/外部鉴权**(见 `docs/research/super-team-blueprint.md` §4 与那一轮讨论)。
- **role≡profile 是 B 的副产品**:正因为选 B(assignee=真 profile),你两轮前在意的"role≡profile≡assignee 三位一体"才成立;选 A 当场就破。
- **取消通道**:board 侧 `archive→SIGKILL`(可达本地 bridge)+ 手侧 `check_run` 轮询自停 —— 同样复用原生生命周期。

---

## 9. 澄清:卡 vs profile vs skill/mcp —— 三个平面别叠(2026-06-14 追加)

这一节回答围绕"上层凭什么派卡、派给谁、skill/mcp 算不算派卡对象"反复出现的四个困惑。
全部以 vendor 原生源码为准(行号针对 2026-06 vendored 树)。

### 9.1 卡和 profile 在物理上不绑定

- 卡是 SQLite `tasks` 表的一行,`assignee TEXT`(`kanban_db.py:978`)—— **普通可空文本列,无外键、无 CHECK、无对 profiles 的校验**。`create_task(..., assignee: Optional[str])`(`kanban_db.py:2052`)接**任意字符串**写进去,`assignee="banana"` 卡照样建出来。
- profile 是文件系统 `~/.hermes/profiles/<name>/` 的目录。**卡与 profile 整个生命里只在一处相遇:dispatch 那一拍的 `profile_exists(assignee)` 查一次**(`kanban_db.py:6163`)。建卡时两者八竿子打不着。
- 推论:**"没 profile 怎么会有卡"是反的** —— 卡完全独立存在;profile 是很久以后(dispatch)才被查的。lane 模型(A,§4)正因此可行:`assignee="orion-cc"` 是合法卡,只是 dispatcher 查到它不是 profile 就不自动起 worker、留给终端 pull。

### 9.2 路由面 = **只有 profile 的 name+description**(skill/mcp/plugin 不在其中)

- 拆解/路由的候选清单怎么拼:`kanban_decompose.py:227` `_build_roster()` 调 `profiles_mod.list_profiles()`,每个 profile 取 `{name, description}`。系统提示(`kanban_decompose.py:60`)原文:"You will be given: - The list of available profiles (each with name + description)"。
- **skill / mcp / plugin 的 description 不进这个清单。** 它们是"某个 profile 拥有的能力",不是和 profile 并列的派卡对象。
- 兜底:LLM 若选了一个不存在的 profile 当 assignee,**改写成 `default_assignee`,子卡 `assignee` 绝不为 None**(`kanban_decompose.py:30-34`)。→ **一张卡的 assignee 永远是一个合法 profile。**
- OC 怎么接上:`gen-profiles` 把 roster 角色描述(does/owns/does_not)物化进 `profile.yaml` 的 `description` —— 正是 `list_profiles()` 读出、喂给 decomposer 的那个字段。**OC 的"team 路由"没造新路由器,只是把角色描述物化成原生 profile description,骑在 `kanban_decompose` 这个原生面上**(ADR 0016)。

### 9.3 建卡不是"命中 description 就建一张"

因果是反的:

1. 大脑/decomposer **先把粗想法拆成几个具体子任务**(拆几张卡由**工作本身**决定,与装了多少 description 无关)。
2. **再**对每个子任务,从 profile 清单里挑 description 最匹配的 profile 当 assignee。
3. 选中的非合法 profile → 改写成 default(§9.2)。

所以 "cto 会不会对 skill/mcp/profile 三种 description 都建卡" → **不会**。cto fan-out 出 N 张卡,每张 assignee 都是某 **profile**;skill/mcp 从不是候选,拿不到卡。

### 9.4 三个平面(关键澄清)

| 平面 | description 属于谁 | 命中后发生什么 | 建卡? |
|---|---|---|---|
| ① 路由面 | 各 **profile** 的 description | decomposer 选一个 profile 当子卡 assignee | **建卡** |
| ② orchestrator 自己的 in-run 工具面 | **cto 自己** profile 配的 skill/mcp | cto 在**当前回合**直接 tool-call | **不建卡** |
| ③ 子 worker 的 in-run 工具面 | 被选中那个 profile 配的 skill/mcp | 该 worker 跑它的卡时直接 tool-call | 不另建卡 |

- skill 以 `<available_skills>` 塞进**正在跑的 agent** 系统提示(`prompt_builder.py:1270`),模型当工具直接调;mcp 同理。这是 in-run 工具选择,**不走看板**。
- **②③ 是同一套机制**(一个 agent 在自己回合里挑自己的工具),只是主体不同(② cto / ③ worker),都与 ①(派卡)无关:① 决定"谁来",②③ 决定"来了之后这回合用哪个工具"。
- **cto 自己的 skill/mcp 被命中 → 当场直接调,不建卡、不走 `profile_exists`、不 dispatch、不 bridge。** 立即、在 run 内、用完即走。唯一把工作变成卡的动作,只有显式 `kanban_create` 交给**另一个** profile。

### 9.5 分界线 + orchestrator 护栏

- **inline 调 vs 建卡** = 原生铁律(`delegate_tool` / `prompt_builder` Do NOT):cto 自己的 skill/mcp / `delegate_task` = **本轮 run 之内**,即时临时 → 直接调,不建卡;`kanban_create` = **活过本轮的跨 agent 交接** → 才建卡,assignee 必为另一 profile。原话:"board tasks are for cross-agent handoffs that **outlive one API loop**"。
- **orchestrator 护栏**(`prompt_builder.py:238`):"**Do NOT execute the work yourself; your job is routing, not implementation.**" —— 这是 **prompt 层软护栏,非机制硬闸**(机制上没人拦 cto 调它挂的任何工具)。
- OC 落成纪律:**cto/chief-of-staff 是 `hand: none` 纯编排位,给它们配的 skill/mcp 应全是编排味**(kanban/consult/roster/plan),不配执行味(写码/部署)。这样"命中即 inline 调"永远在干编排、不越界抢叶子活,② 与 ① 的边界天然守住。

### 9.6 全景图

```
大脑(cto profile)拆活
        │
        ▼  ① 路由面 = list_profiles() 的 name+description  ← OC 用 roster 角色描述填充
   选 assignee ── 必为合法 profile(否则改写成 default_assignee)
        │
        ▼  dispatch:profile_exists(assignee)?
   ┌────┴──────────────────────────────┐
  True                                False
   │                                    │
 起 worker(B 在末行把 argv 换成 bridge)    skip,卡留 ready 等终端 pull(A,lane)
   │
   ▼ ③ worker 干活时,才用它 profile 内配的 skill/mcp/plugin —— 直接 tool-call,不另建卡

  (② cto 自己的 skill/mcp 同理:在 cto 自己回合里直接 tool-call,从不进看板)
```

一句话:**派卡只认 profile 的 description(①);任何 agent —— cto 或 worker —— 用自己挂的 skill/mcp 都是它本回合的直接 tool-call(②③),永不建卡。卡和 profile 物理解耦,只在 dispatch 的 `profile_exists` 处相遇一次。**

---

## 10. 元信息
- 调研日期:2026-06-11(§1–8)、2026-06-14 追加 §9(卡/profile/skill-mcp 三平面澄清)
- 方法:vendored `hermes-agent` 源码精读 + 工业队列/HITL/CC 编排项目的开源先例调研
- 关联:ADR 0009/0010(Hermes-centric;`architecture-hermes-centric-pivot`)、ADR 0014(team 抽象简化)、ADR 0016(原生路由对齐;roster 描述物化进 profile.yaml)、`docs/research/super-team-blueprint.md`、`hermes-patches/0001-kanban-handoff-worker.patch`、`brain-mcp/bridge.py`
- 关键代码锚点:`kanban_db.py`(建表 `assignee:978`、`create_task:2052`、`_canonical_assignee:1986`、nonspawnable skip `6149-6170`、`_default_spawn:6470`、`_handoff_worker_argv:6428`、handoff override `6608-6617`、`claim_task:2972`)、`kanban_decompose.py`(`_build_roster:227`、系统提示 `60`、非法 assignee 改写 `30-34`)、`agent/prompt_builder.py`(派卡 `226-229`、orchestrator 模式 `238`、`<available_skills>:1270`)、`tools/delegate_tool.py:1918`、`brain-mcp/bridge.py`、`team/scripts/gen-handoff-roles.py`

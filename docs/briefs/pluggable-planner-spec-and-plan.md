# 可插拔规划者 —— 规格与实施计划

> **状态:** draft-for-review
>
> **目标:** 把「谁能把一件 WorkItem 拆成 Card DAG」从**座舱独占**改为**任意手可发起**,
> 同时不动单一 authority、不动 ADR 0009 单写者、不动存储层。
>
> **本计划明确包含:** 面定义放开(`team_commit` 进手面)、`planner_ref` 落点、拆卡契约
> 从静默丢弃改为显式校验、命令面措辞收敛、被作废断言的替换。
>
> **本计划明确不包含:** ① 座舱看板上直接触发拆卡(要往 `BOARD_ACTIONS` 闭集加动作,
> 正面撞 ADR 0083 §3 已逐条判过的「改图 = 改执行计划」裁决,需单独立项);
> ② WorkItem 级规划租约(见 §5,省钱不救命,可后置);③ 任何存储层改动。

---

## 0. 决策摘要

**一句话:规划权是第五根正交轴,它今天被焊在实例配置与座舱面上,本轮把它拆下来。**

CLAUDE.md 已声明四根正交轴(User/Principal × Role/Profile × Hand/Engine × A2A boundary)。
本轮发现的是第五根:**规划权(谁把业务事实编译成执行事实)**。它当前有两处焊点:

| 焊点 | 位置 | 性质 |
|---|---|---|
| 拆卡的 aux 模型是实例级配置 | `config.yaml` 的 `auxiliary.kanban_decomposer` | 默认绑定,非架构约束 |
| 拆卡入口只对座舱进程注册 | `brain-mcp/gate/persona.py` 的 `TEAM_INTENTS` | **早期约束,本轮清理** |

**关键认知:可插拔规划器的机制早已实现并在生产并行跑**(见 §2.2)。本轮不是造能力,是**开放能力**。

---

## 1. 目标架构与命名

### 1.1 为什么不叫「无主」

早期讨论用过「一脑多手 / 打平无主」两种模式的说法。**「无主」这个词是错的,而且错得危险。**

数据库里的无主(Dynamo/Cassandra)分类轴是**谁接受对复制状态的写**,它买的是分区下的写可用性,
付的是版本向量、siblings、read-repair。而本架构要打平的是**发起权**,不是状态 ——
状态(Card/DAG/Run)恒有唯一 authority,这是 ADR 0081 的不变式。

用错这个词的实际风险:会诱导实现者去建根本不需要的 quorum/merge 机械。
本 repo 已因类似误判吃过一次亏 —— `docs/design/1-citizens/workitem.md` 记着一套从未部署就被删掉的
第二份 Task authority。

### 1.2 正确的名字:存算分离 · 单写者定序 · 规划者可插拔

| 层 | OC 里是谁 | 性质 |
|---|---|---|
| 共享存储(authority) | Hermes `kanban.db` + WorkItem manifest | 单份,在核心机,**不复制** |
| 单写者 / 定序 | brain-mcp(ADR 0009) | 唯一写入口,天然无冲突 |
| 无状态算力 | 手(CC / Codex / Hermes worker) | **可互换、任意一只都能发起规划** |
| 领导权 | 每件 WorkItem 的发起者 | **一活一规划者**(见 §1.3) |

**日常简称:单内核、多规划者。**

对照后端母语,三个等价说法(按用途选):

- **跟人解释「为什么这不叫无主」** → 无状态服务 + 共享存储。一个服务部 10 个副本没有哪个是主,
  加一台不用选主 —— 因为状态不在副本上。没人管这叫无主架构。
- **写设计文档描述机制** → 电商拆单。订单(WorkItem)→ 拆单服务(planner)读仓库能力表
  (roster + profile `description`)→ 产出履约单(Card)。拆单服务无状态、可多副本、
  可挂多套策略,产出都进同一张履约单表。
- **有人质疑「有先例吗」** → Buildkite 动态 pipeline。任何 agent 都能 `pipeline upload`
  往运行中的 build 图里追加步骤;图在服务端一份,生成图的人可插拔。跑了十年的商业产品。

### 1.3 一活一规划者

「同一件活,同一时刻只有一个人在拆。」

这**不是**数据分片 —— 存储不切,还是一份。它是 `work_lease` 的思路上提一层:
`work_lease.py:10` 明写「租约只影响 `work_next` 的**呈现**,不写 board、不碰原生状态机」,
它没有把 kanban 切成几份。同样的建议性锁,作用域从 Card 抬到 WorkItem。

命名沿用 ADR 0087 的「一活一板」(`wi_<id>`),同构且无存储含义。
**零新抽象** —— 一活一板已经给每件活准备好了物理边界,租约直接挂那个 board。

⚠️ **租约是省钱机制,不是安全机制。** 正确性由 ADR 0009 单写者 +
`workitem_store.py:180` 的 `expected_revision` 乐观并发保证;租约只防两只手同时拆同一件活、
白烧一轮 LLM。`work_lease.py:25` 自己也讲过「建议性锁挡不住任何事」。故本轮可后置。

---

## 2. 调研结论

> ✅ **本节结论已于 2026-08-04 对核心机活容器核验**(只读,未部署、未改动)。
> brain-mcp 源码是从本 repo **bind-mount** 进容器的(`/home/claude-user/workspace/one-creator/brain-mcp
> -> /one-creator/brain-mcp`),故**部署态与 repo 零漂移** —— 静态阅读即等于现网事实。
>
> | 待验项 | 结果 |
> |---|---|
> | thin/座舱是否两个独立进程 | ✅ 三个容器:`oc-brain-mcp`(:8930,无 `OC_MCP_PERSONA` → 默认 `hand`)· `oc-brain-mcp-orchestrator`(:8932,`OC_MCP_PERSONA=orchestrator`)· `oc-brain-mcp-cockpit-bot`(:8933) |
> | `decompose_fn` 注入接缝是否真在部署版本里 | ✅ `plan_tools.py:77/95/108/225` 逐行确认 |
> | `HAND_SURFACE` 实际基数 | ✅ **15**(与本文一致) |
> | `team_commit` 是否真不在手面 | ✅ `team_commit in HAND_SURFACE == False`;`TEAM_INTENTS == {team_commit, team_discuss}` |
> | 开 `team_commit` 会否误伤整板失明 | ✅ **不会** —— `recall_board` 的失明由 `recall_api.py:103` 的 `PERSONA.is_orchestrator()` **独立运行时判定**,与面成员无关 |
> | `DEMOTED ∩ HAND` 基线 | ✅ 已为空集(W0 步骤 4 的新断言可直接立) |

### 2.1 Hermes Kanban:够,接缝正好在对的位置

Hermes 内部**规划与写图本来就是两层**:

```
decompose_task()                    ← LLM 调用(aux 模型)
   └─ kb.decompose_triage_task()    ← 纯结构原语,不含 LLM
```

`vendor/hermes-agent/hermes_cli/kanban_decompose.py:489` 调的那个原语签名是
`(conn, task_id, root_assignee, children, author, auto_promote)`,吃一个
`[{title, body, assignee, parents(索引)}]` 列表,原子建子卡 + 连边 + root `triage→todo`。

→ **任何能产出 children 列表的规划者都能走同一条写图路径。Hermes 侧零改动。**

`decompose_task` 自身签名 `(task_id, *, author, timeout)` 不接受注入的图,但不需要它接受 ——
下层原语是公开的,brain-mcp 已经直接调它(见 §2.2)。

### 2.2 brain-mcp:可插拔规划器已实现并在生产并行跑

**本次调研最重要的发现。** `brain-mcp/native/kanban/plan_tools.py:76`:

```python
def prepare_goal(goal, *, board=None, context=None, assignee=None,
                 decompose_fn=None, cfg=None, db_path=None):
    ...
    decompose_fn = decompose_fn or _default_decompose   # :95
```

**`decompose_fn` 是注入参数。** 两个规划器已经挂在上面:

| 入口 | 规划器 | 场景 |
|---|---|---|
| `prepare_goal` 默认 | `_default_decompose` → 原生 aux LLM | ①,便宜,人不在时 |
| `stage_plan`(`:236` 的 `_structural`) | CC/Opus 拆好的图,**不调 LLM** | ②,人在场 |

而且 `stage_plan:191-206` 已做 **profile-landing parity**:用**与原生同一套**
`_build_roster()` / `_normalize_assignee_choice` / `default_assignee` 校验改写 assignee,
并把改写结果明告用户(`reassigned`),避免落下 dispatcher 判 `nonspawnable` 的僵尸卡。

契约也已存在:`_normalize_subtasks:157` 定义 `{title, body?, assignee?, depends_on?(0-based)}`。

→ **「多规划者、单写图」不是待建功能,是已部署事实。「Hermes 是规划主」在这一层根本不成立。**

### 2.3 座舱前端:能适配,且比预想省事

- `cockpit/contract/board.ts` 已原生呈现 Hermes **六列**(2026-08-01 从 5 态改回 6 态,
  理由正是「看板要在 Cockpit 里原生呈现」)。
- **状态归并在 Brain 投影侧**(`gate/egress.py::board_status`),不在前端 →
  规划者变多,前端一行不用改,卡还是卡。
- `cockpit/contract/cockpit.ts:24-30` + `board.ts:6`:`workitems` 与 `board` **并列不合并**,
  「DAG 刻意不上卷到 WorkItem 层」。这个切分对本轮有利 ——
  多规划者只改**图怎么产生**,不改图**怎么读**。

**唯一撞墙处**:`BOARD_ACTIONS`(7 个)里没有 plan/decompose,且 `board-actions.gen.ts` 注释
明写不放行「改依赖边 —— 改图 = 改执行计划,风险等级完全不同」(ADR 0083 §3)。
故「座舱看板上直接触发拆卡」**排除出本轮**(见卷首「不包含」)。

好消息:`board-actions.gen.ts` 是**生成物**,源头是 `persona.py::BOARD_WRITES` ——
将来真要加,工作量在 persona.py,前端自动带出。

### 2.4 命令面:改措辞,不改结构

`team/core/commands/work.md` 形状已全对,`/work plan` 就是那个入口。
`team.md:25` **早已承认多编排器**:「标出哪些是 orchestrator(有 `kanban-orchestrator` 能力
= 能拆卡,**非 cto 专属**)」。

要删的只是面限定语:`work.md:4` header 的「plan 段=座舱面(team_commit cockpit-only)」、
`work.md:49` 「只 founder 座舱(:8932)可调」整句、`work.md:51` 那整段「先验面再下结论」教程
(它存在的唯一理由就是这条限制)。

---

## 3. 差距清单

| # | 差什么 | 证据 | 严重度 |
|---|---|---|---|
| ① | 规划入口只对座舱**进程**注册 | `persona.py` `TEAM_INTENTS` cockpit-only;`dispatch.py:29` `PERSONA.denied`;`selftest_persona.py:119` 断言 `TEAM.isdisjoint(HAND)` | 拦路 |
| ② | `planner_ref` 无落点 | WorkItem `IDENTITY_FIELDS` 只有 `schema_version/id/project_ref/created_by_ref/created_at` | **现存缺陷** |
| ③ | 拆卡契约是静默丢弃 | `_normalize_subtasks:163-167` 非 dict `continue`、空 title `continue` | 可诊断性 |
| ④ | 无 WorkItem 级规划租约 | `work_lease` 是卡级;WorkItem 侧只有 `expected_revision` | 省钱,可后置 |

**② 现在就是缺陷,不是未来需求** —— 两个规划器**已经在并行生产**,却分不出哪张图是谁拆的。

**③ 的实质**:单规划者时静默丢弃叫「宽容」;多规划者时它叫**不可诊断** ——
分不清是 planner 拆得少,还是被悄悄吃了。

### 3.1 ① 要保留的精度:只开一半失明

ADR 0011 的失明有**两半**:看不见整板 + 不能写控制结构。

- 「看得见团队」这半 **ADR 0041 早已开**(`READ_TEAM` = `team_surface/roster/resources`)。
- 本轮只开第二半的**规划**部分。

→ **开 `team_commit`,但 `recall_board` 的整板失明保持关闭**;`team_discuss` 也留座舱
(议事和规划不是一回事)。规划一件新活需要看见团队,**不需要**看见别人的卡。

---

## 4. 实施计划

按依赖排。每步独立可回滚。

### W0 —— 面定义放开(`team_commit` → 手面)

1. `brain-mcp/gate/persona.py`:新增常量 `PLAN_INTENTS = frozenset({"team_commit"})`,
   并入 `HAND_SURFACE`(15 → 16)。**不往 `HAND_SURFACE` 字面量里塞裸串**(沿用 ADR 0084 ② 的做法)。
   `TEAM_INTENTS` 收缩为 `{"team_discuss"}`。
2. `brain-mcp/intent/control/dispatch.py:29`:去掉 `team_commit` 的 `PERSONA.denied` 分支。
3. 确认 `server.py` 的注册闸键覆盖新常量(ADR 0084 踩过这个坑:面定义改了但 wire 上注册不上去)。
4. **断言替换,不得只删不补**(ADR 0084 ⑤ 既定纪律):
   `selftest_persona.py:119` 的 `TEAM.isdisjoint(HAND)` 作废 → 换成
   「`team_discuss ∉ HAND`」+「`team_commit ∈ HAND`」+「`DEMOTED ∩ HAND == ∅`」。
5. 跑 `tools/gen-cockpit-artifacts.py` 重生成 `cockpit/contract/brain-surface.gen.ts`。

**验收:** thin(:8930)`tools/list` = 16;`board-actions.gen.ts` 无变化(本轮不碰看板动作闭集)。

> **实操要点(2026-08-04 核验得出):** brain-mcp 源码是 **bind-mount** 进容器的,
> 改 `persona.py` 对容器**立即可见,无需重建镜像**;但**面是注册期决定的**
> (`server.py` 按 persona 条件注册),故必须 `docker restart oc-brain-mcp` 才会
> 在 wire 上出现第 16 个工具。座舱(`oc-brain-mcp-orchestrator`)与 panel
> (`oc-brain-mcp-cockpit-bot`)本轮面不变,但共用同一份源码 —— 重启前先确认
> 它们的面基数没被误改。

### W1 —— `planner_ref` 落点

1. WorkItem manifest 加 `planner_ref`(**非 identity 字段**,可变;形如 `agent://cc-opus`
   / `agent://hermes-aux`)。
2. `stage_plan` / `prepare_goal` 各写各的标识。
3. `workitem_get` / `workitem_list` 投影带出。

**验收:** 两个规划器各拆一件活,`workitem_get` 能分出哪张图是谁拆的。

⚠️ **不得复用 `created_by_ref`**:owner 是租户不变式(「恰好一个 owner,所有权永不共享」),
planner 是能力绑定。合并了就没法让 A 帮 B 拆 B 的活。

### W2 —— 拆卡契约显式化

`_normalize_subtasks` 静默丢弃 → 显式校验报错(非 dict / 空 title / 越界 `depends_on`
各自明确回错),错误信息带 index。

**验收:** 传一个非法 subtask,返回明确错误而非少落一张卡。

### W3 —— 命令面收敛

按 §2.4 删 `work.md` 三处面限定语;`/work plan` 新增一条:**声明自己是哪个 planner**
并写进 `planner_ref`(否则 W1 落不了地)。

### W4(可选,后置)—— 一活一规划者租约

挂在 ADR 0087 的 `wi_<id>` 活板上。**建议性锁**,与 `work_lease` 同范式:
只影响呈现,不写 board、不碰状态机。

---

## 5. 验收标准

1. 一只普通手(非座舱)能完成一次完整的 `/work plan`,落卡成功。
2. 同一件 WorkItem 分别由两个规划器拆,产物形状一致(同一 schema),且可区分来源。
3. `recall_board` 在手面仍只回本人卡(失明第一半未被误伤)。
4. `team_discuss` 在手面仍不可达。
5. 四道 semantic 闸复绿:validate / build --check / inventory --check / handbook。
6. 座舱前端零改动仍正常渲染看板。

---

## 6. 风险与对策

| 风险 | 对策 |
|---|---|
| 面定义改了但 wire 未注册(ADR 0084 原样踩过) | W0 步骤 3 显式核 `server.py` 注册闸键 |
| 删旧断言不补新断言 → 边界无人守 | W0 步骤 4 列为硬要求 |
| 被 spawn 的 subagent 自行拆卡造成图爆炸 | 沿用 ADR 0038 分工:wire 给能力,`work.md` 收窄壳给纪律;原生 triage 门兜递归 |
| 两个规划器产出形状不一致 | W2 的 schema 是唯一收口;验收标准 2 守 |
| 静态阅读结论与实际部署不符 | 全部结论进 core preflight 复核后再动手 |

---

## 7. 相关文档

- 判据链:ADR 0011(失明)→ 0041(只读团队咨询开放)→ 0084(WorkItem intake 开放)→ 本轮(规划开放)
- 不变式来源:ADR 0009(单写者)· 0081(Hermes 单 Task authority)· 0087(一活一板)
- 撞墙裁决:ADR 0083 §3(看板写动作闭集)
- 设计章节:`docs/design/2-interfaces/interfaces.md` · `execution-model.md` · `command-surface.md` · `workitem-execution.md`

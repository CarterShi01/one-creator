# Context 作为域内 child Role —— 设计与详细执行方案

> **已被取代（2026-09-08）：** 本文保留为历史设计记录。Work/Project 的当前 Agent 表面已由
> [Task Publication 迁移规格与实施计划](task-publication-migration-spec-and-plan.md) 取代：Task 输入/执行、
> Task 结果发布与 Root 长期知识发布不再共用一个 `context` child Role。当前事实以
> `docs/design/10-application/context.md` 和源码为准。
>
> **状态:设计草案,尚未实施。** 本文是把「每个一级公民内部的 context」在 `oc_app`(Contexture 业务应用)
> 中重新立成一等件的目标设计与执行计划。当前代码事实以源码、`oc_app/`、`docs/design/` 为准。
>
> **上游对齐:**[`contexture-oc-app-target-architecture.md`](contexture-oc-app-target-architecture.md)
> (Domain-first / Layer-second、Controller = Role/Skill/Tool + 路由与披露)、
> [`final-architecture-migration-cleanup-execution-plan.md`](final-architecture-migration-cleanup-execution-plan.md)
> (`domain/`、`brain-mcp/` 终态退役)。
>
> **历史设计依据:**[`context-protocol-object-db-spec-and-plan.md`](context-protocol-object-db-spec-and-plan.md) §0.1、
> [`context-kernel-framework.md`](context-kernel-framework.md) §2.2、`docs/adr/0095`、`docs/design/3-control/context.md`。
>
> **范围纪律:**先立新形态、shadow 比对、再切 authority、最后删旧路径。不长期双写、双读或保留第二 Context truth。

---

## 0. 一句话与最终目标

**每个一级公民(Goal / WorkItem / Project …)内部的 context 是一项「管理」责任,不是一个散落的 helper。**
它在 Contexture 里的正确形态是**域 Role 下的一个 child Role**:它自成一簇「读 pack + 管 config」的工具,
统一抽象(编译 / 预算 / 披露 / 校验)走一个共享 base/工厂,各域只特化「现场声明」与「继承规则」。

```text
                     ContextRole (base / 工厂)  ——  统一抽象 (C)
              compile 预算[0,64] · required/optional/omit · visibility 闸
              · "写 config 走宿主 CAS" · ContextMember 值对象校验
                                   │  特化
        ┌──────────────────────────┼──────────────────────────┐
        ▼                          ▼                           ▼
  GoalContextRole           WorkItemContextRole          ProjectContextRole
   sources: area/projects/   sources: workitem/work-      sources: project/goals/
     workitems/memory          unit/project/goals/cards     workitems/memory
   inherit ⊆ {project}       inherit ⊆ {project,goals}    inherit ⊆ {goals}
   tools: goal_context(r/o)  tools: workitem_context(r/o) tools: project_context(r/o)
          update_goal_context       update_workitem_context     replace_project_context
        │                          │                           │
        ▼ child of                 ▼ child of                  ▼ child of
     GoalRole                  WorkItemRole                ProjectRole
        │                          │                           │
        └──────────────── Model 层(每域自己) ───────────────────┘
        A. <Host>.context: ContextConfig 字段(实例差异;CAS 寄生宿主 revision)
        B. context 现场声明 + validate_host 规则(类型级)
        解析 pack 里的 ref → memory / work-unit / project 正文
```

### 0.1 最终不变量

1. **Context 无独立身份。** 复用宿主的 identity/owner/visibility/revision;写 config CAS 在宿主 `revision`
   上,不新增 context 表、context ID 或 context 状态机(承 `context-protocol-object-db-spec-and-plan.md` §0.1 #2/#5)。
2. **一个 child Role 一簇工具。** context 的读(compile pack)与写(update/replace config)聚成域 Role 下的
   一个 child Role;与域业务工具(`goal_upsert` 等)分簇(承 Contexture `contexture/core/model/role.py` 的
   children 判据:「需要与兄弟工具隔离的一簇方法是 child Role」)。
3. **编译语义唯一。** budget 硬夹 `[0,64]`、required/optional/omit、visibility 闸只有一份实现(共享 base/工厂),
   各域不得各自重贴(修掉现状把 `[0,64]` 抄在 goal/project、漏在 workitem 的漂移)。
4. **持久 / 运行切分。** 落盘只有 `ContextConfig`(实例差异);principal/receiver/visibility/预算等运行现场只进
   临时 `ContextEnvironment`,永不落盘。
5. **引用不吞并。** pack 只装 ref 与纪律,不装正文;ref 必须稳定 URI 且拒物理路径,由 ContextMember 值对象在构造处强制。
6. **child Role 是类型级的。** `GoalContextRole` 是「Goal 这一种公民的 context 管理分支」,被具体实例参数化;
   不是「每个 goal 实例各起一个 Role」(承 target-arch「实例不进能力树」)。
7. **ContextConfig 类型唯一。** 全仓只有 `oc_app/models/context.py` 一个 `ContextConfig`;删掉 goal 域的本地复制。
8. **渐进披露 = inventory push + ref pull。** child Role 的读工具一次编出有界 inventory(push);正文按 ref 经
   MCP Resource surface 按需拉(pull),两者共用同一套 budget(承 `docs/design/5-surfaces/progressive-disclosure.md`)。

### 0.2 明确不做

- 不把 context 升成 Contexture 的第五原语 / 第四成员类型(`ContextMember` 未被框架采纳,不改框架);child Role +
  值对象在应用层达成同一目标。
- 不建通用 Context CRUD、context 表、`context_compile` 万能 Tool 或跨域 god-role。
- 不把 memory/work-unit/project/desk/notebook 正文塞进 pack 或 SQLite。
- 不新增 context 独立 revision 或 CAS token。
- 不以「兼容」为由保留永久双轨。

---

## 1. 现状摸排(带活锚点)

### 1.1 已经对的部分(保留)

- **A 层已在**:宿主实体已把 context 作为成员字段持有 ——
  `oc_app/domains/goal/models/entities.py:144`、`oc_app/domains/project/models/entities.py:42`、
  `oc_app/modules/workitem/domain/entities.py`。
- **持久模型已在**:`oc_app/models/context.py` 的 `ContextConfig / ContextEnvironment / ContextBinding`
  (pydantic,`extra="forbid"`,ref 稳定 URI 校验)。
- **纯裁剪编译器已在**:`oc_app/models/context_pack.py:29` 的 `compile_pack` + `source/sink/session_envelope`。
- **context 自有写口已在**(佐证 child Role 判据):`oc_app/domains/goal/use_cases/commands.py:28`
  `update_goal_context`、`oc_app/domains/project/use_cases/commands.py:73` `replace_context`;
  写工具 `UpdateGoalContext` 已平挂在 `oc_app/domains/goal/controllers/role.py` 的 `tools=[...]` 里。

### 1.2 要修的回归 / 漂移

| 问题 | 证据 | 目标 |
|---|---|---|
| 编译语义被拷散成每域自由函数 | `oc_app/domains/{goal,project,workitem}/use_cases/context.py` 各一份 | 收敛到共享 base/工厂 |
| `[0,64]` 硬夹不一致 | goal `use_cases/context.py:37`、project 同款重贴;workitem session 路径 `brain-mcp/app/context_compiler.py` 未夹 | 唯一实现,统一夹 |
| `validate_host` 继承表碎片化 | 只有 `oc_app/domains/goal/use_cases/context.py:12` 手查一条;`oc_app/models/context.py` 无 host 级校验 | 收成中央继承表 |
| pack inventory 行零校验 | `oc_app/models/context_pack.py` 的 `source()` 产裸 dict,不校验 token/稳定 URI | ContextMember 值对象,构造即校验 |
| `ContextConfig` 类型分叉 | goal 本地 `oc_app/domains/goal/models/entities.py:91` vs workitem `entities.py:10` 复用共享 | 全仓唯一,删本地 |
| 读 pack 未成能力 | `compile_*_context` 只被 `brain-mcp/app/context_compiler.py` 调,未暴露成 Tool | 每域 child Role 的 read_only 读工具 |
| canon 锚点悬空 | `docs/design/3-control/context.md` 全篇指 `domain/context.py:*`(计划删除) | 改指 `oc_app` 新形态 |

### 1.3 Contexture 框架事实(建模约束)

- Role 只挂 `children / skills / tools` 三类成员(`/home/claude-user/workspace/Contexture/contexture/core/model/role.py:84-86`);
  无 Resource 成员类型(Resource 在 `contexture/core/mcp_interface/resource.py` 的投影层)。
- child Role 判据:「需要与兄弟工具隔离的一簇方法是 child Role」;Tool = 框架确定性执行并返回结果(`tool.py`),
  read 用 `read_only=True`(`tool.py:89`);Skill = 模型照做、不返回结果(`skill.py`)——context 是 computed+返回,故非 Skill。
- Role 是 Python 类,支持工厂/基类组合;框架偏「构造期构建成员、不发现」(`role.py`)。
- Application 以 `roots=(...)` 注册根 Role(`contexture/application.py:39,54`)。

---

## 2. 目标设计

### 2.1 三层职责(A / B / C)

| 层 | 内容 | 落点 |
|---|---|---|
| **A 实例配置** | `<Host>.context: ContextConfig`(策略档 + bindings);无独立 revision,CAS 寄生宿主 | 各域 Model(已在,类型收唯一) |
| **B 类型声明 + 规则** | 该种公民的 sources/sinks/channels 声明 + `validate_host` 继承子集 | 各域(child Role 特化提供的数据 + Model 校验) |
| **C 编译 / 披露机械** | budget[0,64] · required/optional/omit/truncate · visibility 闸 · ContextMember 校验 · 写 config 走宿主 CAS 的纪律 | 共享 `ContextRole` base/工厂 + `oc_app/context/`(或复用 `oc_app/models/context_pack.py` 扩写)|

### 2.2 child Role 形态(以 Goal 为例)

```text
GoalRole (oc_app/domains/goal/controllers/role.py)
├─ children: [ GoalContextRole ]                    ← 新增:context 子分支
│    GoalContextRole = make_context_role(GOAL_CONTEXT_SPEC)   (工厂,承 C)
│      tools:
│        goal_context          (read_only) → 编 pack(委托 C)
│        update_goal_context               → 改 ContextConfig(委托 C 的 CAS 纪律 + Model 写口)
│      特化数据 (B):
│        declare_sources(goal) → area / projects / workitems / memory
│        inheritance_allowed   = {"project"}
│        guide / instructions  = Goal 版
├─ skills: [ ReviewAttention() ]                     ← 不变
└─ tools:  [ ListAreas, UpsertGoal, ... ]            ← 业务工具,移除平挂的 UpdateGoalContext
```

WorkItem / Project 同构:各自 `WorkItemContextRole` / `ProjectContextRole`,只换 §2.1-B 的声明与继承子集。

### 2.3 共享 `ContextRole` 工厂(C 的落地形状,骨架)

```python
# oc_app/context/role.py(新增)
from contexture import Role, Tool
from oc_app.context.compiler import compile_pack, ContextEnvironment  # C 引擎(扩写自 models/context_pack)

@dataclass(frozen=True)
class ContextSpec:
    domain: str
    declare_sources: Callable          # (host) -> list[ContextMember]   —— B
    declare_sinks: Callable
    inheritance_allowed: frozenset[str]  # validate_host 子集              —— B
    guide: dict
    instructions: list[str]
    host_ref_of: Callable              # (channels, key) -> host
    write_command: Callable            # 委托各域 Model 写口(CAS 宿主 revision)

def make_context_role(spec: ContextSpec) -> type[Role]:
    class _ContextRole(Role):
        def __init__(self):
            super().__init__(name="context",
                description=f"Manage the {spec.domain}'s context: what it reads, how much, where it writes.",
                instructions="Read the pack before acting; edit config within the host's revision.",
                tools=[_ReadPack(spec), _WriteConfig(spec)])
    return _ContextRole
```

- `_ReadPack`(`read_only=True`)= 唯一 compile 语义:调 C,吃 `[0,64]`、required/optional/omit、visibility。
- `_WriteConfig` = 校验 `ContextConfig` + `validate_host(spec.inheritance_allowed)` 后,委托 `spec.write_command`
  (即现有 `update_goal_context` / `replace_context`),CAS 在宿主 revision。

### 2.4 ContextMember 值对象(修 §1.2 「pack 行零校验」)

把 `oc_app/models/context_pack.py` 的裸 dict `source()/sink()` 升为 pydantic 值对象(token / 稳定 URI / 拒物理路径 /
audience / budget 在构造处强制),`compile_pack` 只接受值对象。持久 `ContextBinding`(`oc_app/models/context.py`)与
运行 ContextMember 分别管「落盘配置」与「编译产物」,共用同一套校验函数。

---

## 3. 分阶段执行方案

每阶段自带验证闸;未过闸不进下一阶段。全程新旧并存,旧路径(`brain-mcp/app/context_compiler.py`、
各域 `use_cases/context.py` 自由函数)保留到 P5 才删。

### P0 — 收敛类型与共享引擎(无行为变化)
1. 删 `oc_app/domains/goal/models/entities.py:91` 本地 `ContextConfig`,改 `from oc_app.models.context import ContextConfig`;
   `goal_policy` 等改用共享类型。
2. 把 `validate_host(host_kind, inheritance)` 中央表加进 `oc_app/models/context.py`(pydantic `model_validator` 或独立函数)。
3. 把 `ContextEnvironment`(运行态:principal/receiver/visibility/budget,不落盘)加进 `oc_app/context/` 或 `models/`。
4. `compile_pack` 加 `[0,64]` 硬夹(现只夹下界),成为唯一夹点。
- **闸**:全量 selftest 绿;`goal/project/workitem` 三处 `compile_*_context` 输出对旧实现**字节零漂移**(shadow 比对)。

### P1 — 立 ContextMember 值对象
1. 新增值对象(§2.4),迁 `source()/sink()` 产出为值对象;`compile_pack` 收口为只接受值对象。
2. 补构造期校验的单测(token / 稳定 URI / 拒物理路径 / 唯一 id / required≠disabled)。
- **闸**:值对象校验单测绿;pack 输出对 P0 基线零漂移。

### P2 — 立共享 `ContextRole` 工厂
1. 新增 `oc_app/context/role.py`(§2.3)、`oc_app/context/compiler.py`(C 引擎,扩写自 `models/context_pack`)。
2. 用工厂产 `GoalContextRole`,内部委托现有 `compile_goal_context` + `update_goal_context`。
3. 单测:工厂产出的读工具 = P1 基线;写工具 CAS 行为 = 现有 `update_goal_context`。
- **闸**:`test_app_compile` 绿;GoalContextRole 读写单测绿;未接进 GoalRole(仍 shadow)。

### P3 — 接进 Goal 域并 shadow 验证
1. `GoalRole.children += [GoalContextRole()]`;从 `GoalRole.tools` 移除平挂的 `UpdateGoalContext`
   (`oc_app/domains/goal/controllers/role.py`)。
2. 暴露 `goal_context` read_only 工具(此前无);MCP Resource `goal://{slug}/context` 投影同一 pack。
3. shadow:老 `compile_goal_context` 与新 child Role 读工具并行,比对 pack 与能力清单(`.gen` / capability manifest)。
- **闸**:能力清单 diff 只增 `goal/context` 子分支;pack 零漂移;E2E(Goal 会话)通过。

### P4 — 复制到 WorkItem / Project
1. `WorkItemContextRole` / `ProjectContextRole` 特化(§2.2),接进各自 Role。
2. 替换 `brain-mcp/app/context_compiler.py:compile_workitem_session` 的旧路径为新 child Role 读工具
   (顺带修 workitem 漏夹 `[0,64]`)。
3. shadow 比对三域;跑跨域 `test_cross_domain_policies`。
- **闸**:三域 pack 零漂移;workitem session budget 现被硬夹;E2E 全绿。

### P5 — 退役旧路径 + 改 canon
1. 删各域 `use_cases/context.py` 的自由函数与 `brain-mcp/app/context_compiler.py` 的旧 compile(按 final-cleanup 排序)。
2. 改写 `docs/design/3-control/context.md`:锚点从 `domain/context.py:*` 迁到 `oc_app/context/*` 与各 `*ContextRole`;
   讲清「编译在应用层 child Role、不在框架」的终态(≥3 活锚点)。
3. 重生所有下游派生物(`.gen/domain-surfaces.v2.json`、capability manifest、semantic dist),digest 自洽。
- **闸**:无残留 import 旧 `use_cases/context.py`;canon 锚点全活;全量 selftest + E2E 绿。

---

## 4. 验证与回滚

- **字节级 shadow**:P0–P4 每步都以「新输出对上一基线零漂移」为过闸条件,任何 pack 或能力清单漂移即停。
- **回滚点**:P3(Goal 接线)与 P4(workitem session 切换)是行为可见点,各设一个 revert 提交边界;P5 删除前必须 P4 已稳跑一轮 E2E。
- **CAS 不变量测试**:并发改 config 必须只认宿主 revision,无第二 CAS token(invariant #1/#4)。

## 5. 风险与开放问题

1. **工厂 vs 继承**:§2.3 用工厂(组合),符合 Contexture「构造期构建成员」的偏好;若后续需要域覆盖 compile 细节,
   再评估基类。**倾向工厂,先不开继承。**
2. **child Role 的常驻成本**:每域 +1 个 `context` 子分支入口。按渐进披露,L0 只多一行入口描述,成本 O(域数),可接受。
3. **读工具 vs Resource 的边界**:稳定地址默认读用 MCP Resource(`{scheme}://{id}/context`),带 receiver/budget 参数的
   编译用 read_only Tool;两者共用 C,不重复拼装(invariant #8 精神)。**P3 先落 Tool,Resource 投影随后。**
4. **与 `final-architecture-migration-cleanup` 的顺序**:本方案 P5 的删除依赖 `domain/`、`brain-mcp/` 的退役窗口,
   需与该计划对齐排序,不得抢跑。

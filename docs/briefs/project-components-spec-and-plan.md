---
doc: plan
title: "Project 能力项:三层配置与组件闭集的规格与实施计划"
status: draft
owner: architect
summary: "把「一个项目有没有某项能力」从今天散落在 ContextConfig、shell 安装脚本和硬编码源列表里的状态,收成一根显式的轴:类层闭集注册表声明存在哪些能力项,项目只记录偏离,context 只负责装配。同一份能力声明同时决定 agent 上下文包与座舱标签页,这是「两种分辨率」第一次有一个用户可拧的旋钮。domain/ 零改动 —— 公共 context 抽象只被收窄语义,不被增加字段。"
design_refs: ["project", "citizens", "cockpit"]
last_reconciled: "2026-08-17"
---

# Project 能力项

## 目标与验收

**目标**:让「这个项目有没有记忆 / 意图 / 工作项 / 文档标准 / 班子 / 看板」成为一个用户可配置、
系统可读、两侧(人与 agent)都遵守的显式声明。

**验收**(每条都是可执行的检查,不是"能用了"):

1. 一个 `components` 字段为空的项目,行为与今天**逐字节相同** —— 零配置不回归。
2. `project/core/<slug>.yaml` 里写 `components: [{id: memory, enabled: false}]` 之后:
   该项目的 context pack 里没有 memory 源,**且**座舱项目页没有记忆标签页。一处声明,两侧生效。
3. 写一个注册表里不存在的 `id`,或写 `project-document` 而不开 `workitem`,声明层校验**红**。
4. 座舱能区分三态:能力未启用(标签页不出现)· 启用且权威确认为空(`[]`,显示"还没有")·
   启用但读不到(`null`,状态芯片报异常)。三者有三种像素表现,e2e 断言。
5. 对未启用该能力的项目调用其写口,返回 `component_not_enabled`,**不是** `forbidden` /
   `not_found` —— 没开与越权在日志里分得开。
6. `git diff domain/` 为空。

## 分层方法(先立方法,再立实例)

**规则一 · 闭集在类层,偏离在实例层,装配在编译层。** 方向单向,每层只收窄。

```
project/core/components.yaml   类层 · 系统里存在哪些能力项,各自默认开还是关
        ↓ 给出值域
Project.components             实例层 · 这个项目偏离默认的那几条(只记偏离)
        ↓ 给出值域
Project.context                编译层 · 开着的那些里,这次给谁装、装几个、多大预算
```

这不是新发明的层。仓里已有三个同型先例:`project/core/labels.yaml` → `<slug>.yaml`;
`team/core/roster.yaml`(团队池)→ `projects/<slug>/squad.yaml`(这个项目开了谁,
`brain-mcp/app/squad_api.py:13` 的注释原文如此);`storage/core/layout.yaml` → store 绑定。
**能力项是第四例,补的是一个缺席的实例,不是加一根新轴。**

**规则二 · 公共抽象只提供词汇,专有语义住在宿主自己的适配器里。**

`domain/context.py` 提供 `ContextSource` / `ContextConfig` / `compile_context` —— 词汇表,
被 Project、Goal、WorkItem 三个宿主共用(`domain/context.py:241` 的 `validate_host` 就在管这个)。
`project/context.py` 是「Project 怎么用这套词汇」,本来就是专有代码。

所以能力项**只准出现在 `project/`**,且只准通过 `ProjectContext.inventory()` 这一个既有接缝
影响 context。Goal 与 WorkItem 一行不改,也永远看不到能力项这个概念。

**规则三 · 能力开关不是权限边界。** 认证是唯一权限边界。未启用产生的是「前置条件不满足」,
不是「你不许」;两者在出境侧必须是不同的错误码,否则运维分不清没开与越权。

## 为什么不是"多加一个 context 配置项"

今天 `ContextEnvironmentConfig.memory_scopes`(`domain/context.py:62`)正在**同时**回答两个问题:
「这个项目有没有记忆」和「这一次装不装进包」。症状是可观察的:把 `memory_scopes` 里的
`project` 去掉,`project/context.py:48` 确实不装那个源了,**但座舱的记忆标签页照样在、
`memory_doc_write` 照样能写、存储里的文件照样在**。

这不是 bug,是一个字段被迫承担两层语义。能力项这一层落地后,`memory_scopes` 的语义**收窄**
为只回答后者 —— schema 一个字节不动,Goal / WorkItem 完全无感。**这就是"不破坏公共抽象"的
具体含义:共用结构的形状不变,只是它身上被强加的那半个职责被拿走。**

反过来,把能力语义并进 `ContextConfig` 会撞上三堵墙:

1. **有能力项的本体明确不是上下文。** `project-document` 装的是
   `.github/workflows/adr-validate.yml` 和一摞 `*.schema.json`
   (`project/documents/install/install-project-documents.sh:44`) —— 那是 CI 闸,不是给任何
   接收者读的上下文。`squad` 与 `board` 更直接:它们 `context_sources` 为空,只有面。
2. **三态会被压回两态。** `ContextConfig.sources` 现有的 `disabled` 语义是"这次不装进包";
   让它兼任"这个项目没有这项能力",验收 4 的三种渲染就再也表达不出来。
3. **共用结构会被专有语义污染**(规则二)。

## 能力项 ≠ 一级公民(两根正交的轴)

`docs/design/2-citizens/citizens.md:38`:一级公民的判据只有一条 —— **发布了一份 DomainSurface**,
名单在 `domain/compiler/discover.py:9`。

注册表里会同时躺着两类:`project-intent` 有 12 个操作 2 个读面(是公民),
`project-document` 一个都没有(不是公民,它连 `model.py` / `manager.py` 都没有)。
而 `memory` / `workitem` / `desk` 三个公民也都是能力项。

**"是能力项"从不要求"不是公民"。** 前者说这个项目开不开它,后者说它拥不拥有一类业务事实。
关掉时两类行为一致:对未启用的项目,其写口返回 `component_not_enabled`。

## 接口契约(先于实现)

### 一、类层闭集 `project/core/components.yaml`

```yaml
# project/core/components.yaml — 项目能力项闭集(类层)。地位同 labels.yaml:
# 加新能力 = 加一行,刻意注册;typo/漂移即编译失败。
#
# 命名规则:id 用这个东西在系统里本来的名字,不另起小名。
# 所以是 project-intent 而不是 intent,project-document 而不是 documents。
version: 1
components:
- id: memory
  title: 项目记忆
  default: on
  context_sources: [memory]          # 装进 agent 包的源 id(project/context.py 里的 id)
  surfaces: [project.memory]         # 人那一侧的面
  custody_profiles: [git-backed]     # 值域引用自 storage,不在这里发明托管方式
  default_custody: git-backed

- id: workitem
  title: 工作项
  default: on
  context_sources: [workitems]
  surfaces: [project.workitem]

- id: project-intent
  title: 项目意图图
  default: off                       # ← 刻意:见下方「为什么 project-intent 默认关」
  context_sources: [intent]
  surfaces: [project.intent]

- id: project-document
  title: 项目文档标准
  default: off
  requires: [workitem]               # 工作面文档以 WorkItem 为前提
  context_sources: [documents]
  surfaces: [project.documents]
  installs: project/documents/install/install-project-documents.sh

- id: squad
  title: 项目班子
  default: off
  context_sources: []                # 有面无源 —— 能力项严格大于 context 源
  surfaces: [project.squad]

- id: board
  title: 项目看板
  default: off
  context_sources: []
  surfaces: [project.board]
```

**为什么 `project-intent` 默认关。** 它是可选能力而非普遍能力:一个笔记项目或日常项目不需要
规范图。今天改这一档零代价 —— `project/core/` 下七个项目一张意图图都还没建,改 default
不会让任何人失去东西。**这一档是本方案里唯一改变现有行为的地方**(其余能力的 default
都取"维持今天"),所以单独记在这里。

被否决的替代:把 project-intent 从一级公民降级、并入 `project` 的 DomainSurface。
否决理由 —— `docs/design/2-citizens/project.md` 末尾明确写着 Project **不拥有**内部规范图,
理由与它不拥有执行事实同源;并回去,Project 就成了"一条线上的一切都归它",
正是 `citizens.md` 开篇点名的两种病之一。代价也实:41 个文件引用 project-intent。

### 二、解析器 `project/components.py`(新)

```python
"""Resolve which capabilities one project has.

The registry is the closed set (class layer); a project records only its
deviations (instance layer); `ProjectContext.inventory()` decides packing
(compile layer).

Nothing in this module knows what a context pack is. That direction is one-way
on purpose: the shared context vocabulary in `domain/` must stay free of
project-specific concepts, so the dependency points project -> domain and never
back.
"""

@dataclass(frozen=True)
class Component:
    id: str
    title: str
    default: bool
    requires: tuple[str, ...]
    context_sources: tuple[str, ...]
    surfaces: tuple[str, ...]
    custody_profiles: tuple[str, ...]
    default_custody: str | None


def registry() -> Mapping[str, Component]:
    """Load and cache the closed set. Raises on a malformed registry."""


@dataclass(frozen=True)
class ResolvedComponents:
    enabled: frozenset[str]
    custody: Mapping[str, str]

    def has(self, component_id: str) -> bool: ...
    def to_projection(self) -> dict:
        """{id: {"enabled": bool, "custody": str | None}} for every *enabled*
        component. Absent key == not enabled here; see the three-state rule."""


def resolve(deviations) -> ResolvedComponents:
    """registry defaults (+) this project's deviations.

    Raises ComponentContractError on an unknown id, an unsatisfied `requires`,
    or a custody profile outside that component's declared range.
    """
```

### 三、实例层字段 `project/model.py`

```python
    # Only deviations from the registry defaults are stored, so a zero-config
    # project has no `components` key at all. A full table here would drift
    # against the registry the moment a default changes.
    components: list | None = field(
        maxitems=32, uniqueitems=True,
        item=item(annotation=dict, shape={
            "id": field(annotation=str, pattern=_SLUG),
            "enabled": field(annotation=bool),
            "custody": field(annotation=str, pattern=_SLUG),
        }, required=("id",)))
```

沿用 `context_config_field` 里 `binding` 的同一套 `item(shape=…)` 写法
(`domain/context.py:439`),不引入新的字段种类。

### 四、编译层接缝 `project/context.py`

```python
    def inventory(self, subject, environment):
        config = ContextConfig.from_mapping(subject.context, host_kind="project")
        have = resolve(subject.components)
        slug = subject.key
        # the Project row itself is not a component: a project without it is not
        # a project
        sources = [ContextSource("project", "project", Project.ref_of(slug),
                                 "Project facts",
                                 "Read before project-scoped work", required=True)]
        if have.has("project-intent"):
            sources.append(ContextSource("intent", "project-intent", ...))
        if have.has("project-document"):
            sources.append(ContextSource("documents", "project-documents", ...))
        # both layers must nod: the component says whether this project has
        # memory at all, memory_scopes says whether this particular pack carries
        # it. Collapsing the two is what made turning memory off in context
        # leave the cockpit tab standing.
        if have.has("memory") and "project" in config.environment.memory_scopes:
            sources.append(ContextSource("memory", "memory", ...))
        for goal in subject.goals or []:
            sources.append(ContextSource("goal-%s" % goal, "goal", ...))
        if have.has("workitem"):
            sources.append(ContextSource("workitems", "workitems", ...))
        sources.extend(_explicit_sources(config))
        return ContextInventory(tuple(sources), self.default_sinks, self.default_channels)
```

### 五、写口 `project_component_set`

按 `squad_set` 的先例独立成操作,**不**折进 `project_upsert` —— 开关能力是刻意行为,
不该搭在一次顺手的字段更新上(同 `exposure` 不给写口的理由,`project/manager.py:159`)。

```
project_component_set(project, component, enabled, custody=None, expected_revision)
  -> {component, enabled, custody, revision}
```

CAS 必需。**关闭不删数据** —— disable 可逆,destroy 不可逆,这是两件事。

### 六、出境契约 `cockpit/contract/cockpit.ts`

```ts
/**
 * Which capabilities this project has. Three states, and they must stay three:
 *   null            — unreachable (snapshot source down / not wired)
 *   missing key     — that component is not enabled for this project
 *   present + data  — enabled; then `[]` is authoritative empty, `null` unreachable
 */
components: Record<string, { enabled: boolean; custody?: string }> | null;
```

## 实施步骤

每步独立可验。除 S9 外都不碰前端。

### S1 · 闭集注册表
写 `project/core/components.yaml`,内容如上。
**验**:`python -c "import yaml,sys; d=yaml.safe_load(open('project/core/components.yaml')); assert d['version']==1 and len(d['components'])==6"`

### S2 · 解析器与红绿例
写 `project/components.py`(接口契约二)与 `project/project-ops/selftest_components.py`。
红绿例至少覆盖:默认解析 · 未知 id 报错 · `requires` 不满足报错 · custody 越界报错 ·
空偏离等于全默认 · `to_projection()` 不含未启用项。
**验**:`python project/project-ops/selftest_components.py` 全绿。

### S3 · 实例层字段
`project/model.py` 加 `components`(契约三)。
**验**:`python project/project-ops/selftest_lifecycle.py`;且已有七个 `project/core/*.yaml`
不加该字段仍能加载。

### S4 · 声明层校验
`project/declarations.py` 在 `project_view`(`:68`)之后接一道 `resolve()`,让非法声明在
编译期红。
**验**:临时给某个 `project/core/<slug>.yaml` 写 `components: [{id: nope}]`,
`python project/project-ops/validate_projects.py`(或现有校验入口)必须红;移除后转绿。

### S5 · 编译层接缝
`project/context.py` 按契约四改。
**验**:`git diff --stat domain/` 为空;`python project/project-ops/selftest_lifecycle.py` 全绿;
新增一例断言"关掉 memory 后 pack 里没有 memory 源,且关掉 project-intent 后没有 intent 源"。

### S6 · 写口与错误码
`project/manager.py` 加 `project_component_set`;在 `project-intent` / `memory` /
`workitem` 三个域的写口前置一道能力检查,未启用返回 `component_not_enabled`。
**验**:对一个 `project-intent: false` 的项目调 `project_intent_create`,
错误码是 `component_not_enabled`;对一个无权项目调同一个口,错误码仍是 `not_found`。
**两个码不许合并** —— 这是规则三的红绿例。

### S7 · 投影出境
`brain-mcp/app/adapters/projects.py` 带上 `to_projection()`;
`brain-mcp/kernel/boundary/egress.py` 加白名单函数(只放 `enabled` / `custody`,
不放 `title` / `installs` —— 那是类层的东西,不该逐项目广播)。
**验**:`python brain-mcp/app/snapshot.py --selftest`,新增断言"投影里不出现未启用的 id"
与"投影里不出现 installs 字段"。

### S8 · 前端契约
`cockpit/contract/cockpit.ts` 加字段(契约六);`cockpit/panel/src/project.ts:666`
的 `toProjectCard` 透传,**源缺席时给 `null` 而不是 `{}`**。
**验**:`npm run build` 与契约产物无漂移检查。

### S9 · 座舱按能力集渲染
`cockpit/web/src/components/project/ProjectWorkspace.tsx:37` 的标签页数组从常量改为按
`card.components` 计算。概览恒在。URL 里带着一个未启用能力的 `ptab` 时,回落到概览
而不是渲染空页。
**验**:`npx playwright test --config playwright.ui-contract.config.ts ui-contract/contracts.spec.ts` 全绿(含既有的"当前活动"那条,
它上次就抓到过这一页的回归)。

### S10 · 三态的 e2e 契约
新增一条 spec,三个 fixture 项目:未启用 · 启用且空 · 启用且源不可达。断言三种不同渲染。
**验**:该 spec 绿;把实现改成"未启用渲染成空列表"时它必须红 —— 不会红的断言不算断言。

### S11 · 编译产物与全量闸
Project 多一个字段,`brain-surface.gen.ts` 等三份编译契约需重生成。
**验**:全量 —— 文档闸(`validate-adr.py`)· 分层(`check_domain_layout.py`)· persona ·
storage layout · panel smoke · e2e。与本次改动无关的既有失败照实报告,不吞。

## 明确不做

- **不动 `domain/`。** 验收 6 是硬闸。
- **不给 Goal / WorkItem 加 `components`。** 它们没有这个需求,也不该被这个概念污染。
- **不做级联删除。** 关掉能力不删任何数据。
- **不把能力项做成权限。** 规则三。
- **不放开 custody。** `storage/core/layout.yaml:74` 今天只有一个 `project.memory` store,
  所以 `custody` 目前只有一个合法值 `git-backed`。**先摆一个只有一个选项的下拉框是假的自由度** ——
  等 storage 侧真声明了第二个 profile(如 `local-only`)再放开。字段先建,值域先单值。

## 遗留与依赖

- `board` 能力项指向的 `Project.board` 字段今天**没有任何写者**
  (`project/model.py:55` 注释原文)。把它列进注册表是给它一个位置,不是宣称它能用;
  它的 `surfaces` 在座舱侧会是一个空面,直到有人接线。
- `project.notes` / `project.resources` 有权威存储与 ref,但 `/api/resource/read` 缺席,
  今天是死链。它们暂不进注册表 —— **先修死链再给开关**,否则开关打开的是一片空白。
- `project.about` 有 store,未找到读者;同上,暂不进注册表。
- 本方案与 `docs/briefs/cockpit-project-workspace-and-desk-spec-and-plan.md` 直接相接:
  那份把四个标签页建了出来,这份决定它们**在不在**。

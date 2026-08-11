> ⚠️ **历史调研档(去锚定,无权威)。** 一次性调研/落地记录/被取代的旧设计;系统现状以 docs/design/ 为准。
>
> **调研日期 2026-08-11。** 对象是 Palantir Foundry 的 **Ontology** 与 **AIP** 公开文档
> (`palantir.com/docs/foundry/*` + 官方 blog),目的是回答一个具体问题:
> **OC 的「一级公民」能不能、该不该抽象成 ontology?**
>
> **本文不是设计决议。** 现行设计以 [`../design/citizen-object-model.md`](../design/citizen-object-model.md) 为准;
> 本文只提供**对照材料 + 可借鉴项的排序**。凡本文建议被采纳,应落进 design 章节或 ADR,
> 之后**以那边为准,不要回头引本文**。
>
> 可信度图例:✅ 一手官方文档 · 🟡 官方文档 + 本仓代码交叉验证 · ⚠️ 本文推断,未验证。

# Palantir Ontology / Foundry / AIP —— 与 OC 一级公民对象模型的逐层对照

> 一次两轮调研的合并稿:**第一轮**架构与核心概念,**第二轮**实现手法、类封装与命名。
> 第二轮的结论对着 `domain/` 的**真代码**读过(七个 `model.py` 均已迁完),不是对着设计文档空谈。

---

## 0. 一句话

**"一级公民 = ontology" 这个类比成立,但要精确化:OC 今天有的是 Ontology 的语义层 + 动力层,
缺关系代数(link type / object set)、缺多态(interface)、缺一个显式的第三层(dynamic:策略与生命周期)。**

而在**实现层**,Palantir 有五条值得抄,其中两条指向 OC 代码里现存的问题;
另有三条(架构)+ 三条(实现)明确**不该抄**;还有三处 **OC 已经比它强**,应写进不变量别被"对齐"掉。

---

## 1. Palantir Ontology 是什么(架构层)✅

官方定义两句,第二句更准:

> "the digital twin of an organization, integrating the organization's digital assets (datasets and models) into a coherent whole."
>
> "designed to represent the complex, interconnected **decisions** of an enterprise, not simply the data."

**建模的是决策,不是数据。** 这是它和"数据仓库 / 语义层"产品的分界。

### 1.1 三层切法(最该记住的一件事)

| 层 | 装什么 | 官方措辞 |
|---|---|---|
| **Semantic 语义层** | Object types · Properties · Link types | 名词。把数据源映射成业务实体 |
| **Kinetic 动力层** | Action types · Functions | 动词。让组织**改变状态**,同时保住治理与合规 |
| **Dynamic 动态层** | 业务规则 · 权限 · 生命周期 | 行为与策略住这里 |

### 1.2 两个正交的切法

- **四合一**:**Data · Logic · Action · Security 统一在一个表示里**。
  Logic 的跨度官方写明:从简单业务规则 → ML 模型 → LLM 驱动的 function → 多步编排。
- **Language / Engine / Toolchain**:建模语言(objects/links/properties/actions/automations)·
  读写引擎(SQL 查询、实时订阅、事务更新、CDC)· 工具链(OSDK + DevOps)。

### 1.3 数据映射心智模型(死的)

```
dataset ↔ object type    row ↔ object    column ↔ property    join ↔ link type
```

---

## 2. 语义层的构件 ✅

| 构件 | 定义 | 关键细节 |
|---|---|---|
| **Object type** | 现实实体/事件的 **schema 定义**;实例叫 object,集合叫 **object set** | 有 API name / display name / description / **primary key** / **title property** / status / type classes / visibility / groups |
| **Property** | 实体某个特征的 schema 定义 | **Shared property**:跨多个 object type 复用,元数据集中管 |
| **Link type** | 两个 object type 间关系的 schema 定义 | ★ **双向**:天生两侧,**每侧有自己的 display name 与 API name,可独立遍历**;有 **cardinality**;**link 自己可带 properties** |
| **Interface** | 描述"形状与能力",给相关 object type 提供**多态** | 应用可只针对 interface 编程 |
| **Object view** | 单对象中枢页:信息 + 关联对象 + 指标 + 相关分析 | |
| **Type class** | 打在 property / link / action 上的**元数据**,由**下游应用解释** | `media_url` `thumbnail` `icon` `parent`(层级面包屑)`timeseries_id/measure/units`;`analyzer` 是唯一影响索引行为的 kind |
| **Role** | 权限模型,可授到 Ontology 级与单资源级 | |

### 2.1 Property 的元数据全表(第二轮挖到,对 OC 直接有用)✅

| 字段 | 取值 / 例 | 语义 |
|---|---|---|
| **ID** | `start-date` | 应用配置里的引用名 |
| **Display name** | "Start date" | 人看的 |
| **API name** | `startDate` | 代码里的。**同一 object type 内唯一,1–100 字符,有保留字** |
| **RID** | 自动生成 | 系统标识,出现在错误信息里 |
| **Description** | | 用户与建设者都能读 |
| **Status** | `active` / `experimental` / `deprecated` | ★ **schema 级**生命周期 |
| **Visibility** | `prominent` / `normal` / `hidden` | ★ **显著度**(不是权限) |
| **Base type** | date / string / integer … | 决定可用操作 |
| **Keys** | title key / primary key | ★ **主键与标题都只是"某个 property 被指定"** |
| **Render hints** | `searchable` / `sortable` | 给应用的显示与索引提示 |
| **Type classes** | 见上 | 开放扩展点 |

**四个名字分开(ID / display / API / RID)** 与 **status/visibility 两根独立的轴**,
是这一节对 OC 最有价值的两个发现,见 §9.7。

---

## 3. 动力层:Action type 才是重头 ✅

> "a set of changes or edits to objects, property values, and links that a user can take **at once**"

被拆成五个正交部件——**这个拆法是最该看的**:

| 部件 | 干什么 |
|---|---|
| **Parameters** | 用户输入。默认值 · **下拉候选集(约束闭集)** · 可覆盖 · 大数据集的性能与安全考量 |
| **Rules** | 什么条件下发生哪些属性变更 |
| **Submission criteria** | ★ **提交前的校验**——不满足就不能提交,所以 UI 能提前置灰 |
| **Side effects** | 通知 · webhook · 触发 schedule build · 上传媒体与附件 |
| **Security** | 角色 · 读写授权 · 执行前权限校验 |

**生命周期**:定义 → 在所有应用里一致可用 → 提交 → 校验 → **单事务提交到 Ontology** →
所有应用同时反映。全程 **action log 审计,支持 undo/revert**。

### 3.1 Function 与 Action 的分工

**Function** = 服务端代码逻辑(TypeScript / Python,隔离环境执行),
原生支持**读 object 属性、遍历 link、做 Ontology edits**;有**版本与版本区间依赖**。
**Action** = 用户发起的写。两者可组合(function-backed action)。

Function 的落点:Workshop(返回 object set / 撑表格列 / 驱动图表聚合)· Actions ·
查外部系统并回填 · Quiver 自定义指标 · Pipeline Builder。

### 3.2 Ontology edits 的执行模型(有一条纪律值得抄)✅

官方明说:

> "When you run an Ontology edit function in the functions helper in Authoring, **edits are not applied to the actual objects**. The only way to update objects using a function is by configuring an action to use the function."

**写只能经 action 发生,function 自己写不进去。** 这是"写口唯一"的物理实现,不是约定。

另有一条已知坑:对象/链接的修改**在函数执行结束后**才传播到搜索 API,
所以同一次执行内按条件查不到刚改的值;**但按主键取会带上未落地的 edit**。

---

## 4. 后端架构(知道边界在哪,不抄)✅

微服务切分:

| 服务 | 职责 |
|---|---|
| **OMS**(Ontology Metadata Service) | schema 定义:object / link / action type |
| **OSS**(Object Set Service) | 读:搜索、过滤、聚合;object set 有 **static 与 dynamic** 两种定义 |
| **Object Data Funnel** | 编排写入,**同时吃数据源与用户编辑**,保持索引同步 |
| **Actions Service** | 受权限的修改 + 审计 |
| **Object Storage v2** | 把索引与查询子系统**拆开**,支持流式数据源、单 action 最多 10,000 对象 |

安全做到 **cell-level**:mandatory control properties(一个属性可锁住同数据源里其余全部属性)·
markings(多个标记必须**全部**持有)· restricted views(对象继承数据集级策略)。

**对 OC 的用途:只作为"规模到了会长成什么样"的参照。** 见 §10.1。

---

## 5. AIP:agent 怎么接 ontology ✅

设计哲学一句话:

> **先把世界建成可查询、可计算、可执行、可治理的 Ontology,再让 agent 在这个被治理的语义层上操作。**
> 中心是 Ontology,**不是 LLM**。

### 5.1 Agent 的工具类型是个闭集

| 工具类型 | 说明 |
|---|---|
| **Object query** | 声明**哪些 object type 可访问、哪些 property 可见**;支持过滤 / 聚合 / 检视 / **沿 link 遍历** |
| **Action** | 执行一次 ontology 编辑;**可配置为自动执行或需用户确认** |
| **Function** | 调任意 Foundry function(含已发布的 AIP Logic);版本可钉 |
| **Update application variable** | 改**会话/应用状态**——**不是改真相** |
| **Command** | 触发其它 Palantir 应用里的操作 |
| **Request clarification** | ★ **暂停执行,向人要输入**——把"问人"做成一等工具 |

(遗留的 Ontology Semantic Search 工具仍在,但**无引用、无输入输出变量**,已不推荐。)

### 5.2 两条直接命中 OC 论题的细节

1. object query 要 **"specify accessible properties to make queries more token-efficient"** ——
   **按工具做属性投影,官方给的理由就是省 token**。这是 OC「上下文编译器」的同一件事,
   只不过 Palantir 把它做成了**配置项**,OC 把它当**第一性原理**。
2. **Native tool calling**(模型原生、**可并行调多个**、token 效率高)只支持
   action / object query / function / update-variable 四类;**Prompted tool calling** 支持全部
   但**一次只能调一个**,复杂查询要多轮往返。
   —— 他们也在打 [`../design/disclosure-plane.md`](../design/disclosure-plane.md) §5 打过的那一仗。

---

## 6. 开发生命周期 ✅

- **Ontology 变更走分支 + Proposal**:proposal ≈ 针对 ontology 分支的 **Pull Request**,
  自带 review 元数据、名称、变更说明;有 **merge checks**,冲突要 rebase。
  正被 **Global Branching** 取代(**数据源与 ontology 改动统一在一个工作流**)。
- **OSDK**:object type 与 action type 在 IDE 里变成**带类型的 class 与方法签名**;
  **只按你相关的子集生成**;TS / Python / Java / OpenAPI。

官方 blog《Ontology-Oriented Software Development》的论点很硬:

> 传统开发里**每个应用都要重做一遍系统对接**;ontology 让这个翻译**只做一次**,
> 之后写的是 `await aircraft.getSchedule()` 而不是 API 调用与数据库连接
> —— **"programming in the language of the business itself"**。

---

## 7. 与 OC 一级公民的逐项对照 🟡

对照对象:[`../design/citizen-object-model.md`](../design/citizen-object-model.md) + `domain/` 真代码。

| Palantir | OC 今天 | 状态 |
|---|---|---|
| Object type(schema 定义) | `model.py` 的 `Citizen` 子类 | ✅ 有 |
| Property + 约束 | 类型注解 + `domain/field.py` 的 `Field` | ✅ 有 |
| **Semantic / Kinetic 分层** | `model.py` / `manager.py` 分开 | ✅ **独立收敛到同一处** |
| Action type | `@write` / `@transition` / `@append` / `@document` / `@amend` | ✅ 有(且比它细) |
| Function | `@compile` | ✅ 有 |
| Object query / 读面 | `@read` | ✅ 有 |
| 审计日志 | `mutation_contract` | ✅ 有 |
| ID / API name / display name 分离 | `Field.source` · `key_field` · `__key__` | ✅ **独立收敛** |
| Roles / 属性级投影 | `visibility=` + `Manager.__profile__` | 🟡 部分 |
| **Dynamic 层(策略/生命周期独立)** | 散在 `founder_only` / `visibility` / `gate` 里 | ⚠️ **无显式层** |
| **Link type(一等关系)** | 只有单向外键 `area: Area` + 手写反向 `@derived` | ❌ **缺** |
| **Interface(多态)** | — | ❌ **缺** |
| **Object set(集合是一等物)** | 只有 list 返回值 | ❌ **缺** |
| **Type class(可扩展元数据)** | 只有硬编码的 `founder_only` / `derived` / `maxlen` 等 | ❌ **缺** |
| **Proposal(schema 变更评审)** | git PR(schema 改动无专门闸) | ⚠️ 弱 |

---

## 8. 架构层可借鉴(按 OC 收益排序)⚠️

### 8.1 Link type 升为一等公民 —— 最大的一块

`@derived def goals()` 是**手写的反向 link**,`area: Area` 是**单向外键**。
按 OC 自己的判据「一件事只写一处」,一条关系现在写了两处(正向注解 + 反向 derived),
而且反向那份是**方法体里的代码**,会漂。

Palantir:声明一次 link type,**两侧各有 API name,都可遍历**,link 自己还能带属性
(例:"这个 project 承载这个 goal 的**权重**"——这个数据 OC 今天无处安放)。

多 agent 的世界里,agent 需要的是**沿图遍历**,而不是每个域各自提供一个 join 好的 `@compile`。

### 8.2 Interface / 多态 —— 直接压掉 L0 常驻成本

OC 现在常驻 = **O(域数) = 7 个域路由器**。但七个公民共享多少形状?
(`status` / `title` / `why` / owner / horizon)。有了 interface,可以有一个面对
"所有实现了 `Trackable` 的东西"的工具,常驻从 O(域) 降到 **O(interface)**,
而且**新增域时 agent 不需要学新工具**。这是「常驻 = O(域数)」不变量的下一个台阶。

### 8.3 Submission criteria = 把 `gate=` 从 `@compile` 推广到 `@write`

Palantir 的 action **提交前**就知道能不能提交(所以 UI 能置灰、agent 能不列它)。
OC 今天 `gate=` 只挂在 `@compile`(`domain/manager.py:245`),**写动词永远出现在 L1**,
前提不满足时靠模型读散文自觉。改成写动词也带 `gate=` 后,
**不满足前提的写动词根本不出现在 L1** —— 与 `founder_only` 同一条纪律:
**模型看不见的东西谈不上绕过。**

### 8.4 属性投影按工具/受众配置

OC 刚落地 `@read(audience=)`。Palantir 走得更远:**同一 object type,不同 agent 工具暴露不同的 property 子集**,
理由明写是 token 效率。把 `fields=` / `projection=` 做成 `@read` 的参数,
上下文编译器就从"整对象 or 不给"变成**连续可调**。

### 8.5 `request_clarification` 作为一等工具

OC 有 `approval_prepare`(写前要人确认),但没有**读/判断阶段**"我信息不足,问创始人"这个动作。
对 exception-first 的设计,这是 agent 主动降低边界熵的唯一出口。

### 8.6 Type class 作为开放扩展点

OC 每加一种元数据就加一个装饰器。Palantir 的 type class 是**开放 kind + 值**,
下游自己解释(`hubble` kind 管渲染,`analyzer` kind 管索引)。
给 OC 一个通用挂点,就不必为每个新投影需求改基类。

---

## 9. 实现层可借鉴(对着 `domain/` 真代码)🟡

### 9.1 保留字撞车:Palantir 有防线,OC 没有

Palantir 规定 API name **"有一批保留字不能用"**、同 object type 内唯一、1–100 字符。

`Citizen` 基类当前占用这 16 个**裸公共名**(`python3 -c "dir(Citizen)"` 实测):

```
all  amend  append  check  check_all  create  get  key
keys  ref  ref_of  rows  scheme  to_dict  transition  upsert
```

`_assign()` 用 `setattr(obj, name, value)` 铺实例属性(`domain/citizen.py:151` 与 `:154`)。后果分两种:

| 撞的成员 | 后果 |
|---|---|
| `key` / `ref`(**property**,data descriptor) | `setattr` 抛 `AttributeError` —— **响亮**,可接受 |
| `check` / `to_dict` / `all` / `keys` / `scheme` …(方法) | 实例属性**静默遮蔽**类方法 |

最坏一条:某公民声明 `check: str` → 该实例的 `check()` 变成字符串 →
`check_all()` 里抛 `TypeError`,**错误信息指向基类,不指向那行声明**。
`scheme` 尤其现实——`domain.yaml` 里本来就有 `refs.schemes` 这个词汇。

**实测:七个 `model.py` 当前无撞名。这是隐患不是 bug。** 修法五行:

```python
_RESERVED = frozenset(n for n in dir(Citizen) if not n.startswith("_"))
# __init_subclass__ 内:
clash = _RESERVED & set(cls.__fields__)
if clash:
    raise TypeError(f"{cls.__name__} 的字段名撞基类成员:{sorted(clash)}")
```

Palantir 更深一层的做法是**用 sigil 彻底腾空命名空间**:TS OSDK 把全部框架面放在 `$` 后
(`$primaryKey` `$apiName` `$rid`,过滤器 `$eq` `$lt` `$and` `$isNull`,分页 `$pageSize`,
动作选项 `$returnEdits`)——**用户属性永远拿不到 `$` 开头的名字,所以永不撞**。
OC 的**类级**元数据已在 `__dunder__` 里(`__key__` `__fields__` `__invariants__`),
但**公共方法面是裸的**。全面改 sigil 代价大;**那道断言是 5% 成本拿 90% 收益**。

### 9.2 主键不是字段 —— 一个建模决定泄漏到十来处

Palantir 的模型:**primary key 就是一个 property,只是被"指定"为主键**(title property 同理)。
OC 的模型:**key 在 `__fields__` 之外**。

代价在代码里可数。`cls.__key__` 作为**字符串**参与拼装,出现在 `domain/citizen.py`:

```
:299   setattr(self, cls.__key__, values.get(cls.__key__))
:373   out = {self.__class__.__key__: self.key} if with_key else {}
:444   next((r for r in store.read() if r.get(cls.__key__) == key), None)
:456   probe = cls._from_row(dict(ordered, **{cls.__key__: key}))
:487   entry = {k: v for k, v in old.items() if k != cls.__key__}
:535 :542 :545 :593 :628   同型再出现五次
```

外加 `_assign(..., key_name=)` · `_resolve_row(..., key_name=)` · `to_dict(with_key=)`
三个**只为主键存在的参数**;`{k: v for k, v in old.items() if k != cls.__key__}` 抄了两遍(`:487` `:628`)。

若 key 是一个带 `is_key=True` 的普通 `Field`:`__fields__` 声明序天然含主键 →
`_ordered_dict` 不用特判 → `to_dict()` 不需要 `with_key` → `dict(ordered, **{...})` 全消失 →
`_merge` 的排除行变成 `spec.is_key` 判断。

> **判断:OC 现在为"主键特殊"付的税,大于它省下的。**

### 9.3 `Field` 升成描述符 —— 收益有限但真实,别夸大

`Field` 已有 `__slots__`(好),但**不是描述符**:没有 `__set_name__`,
所以 `domain/field.py:86` 写着 `self.name = None  # 由 Citizen.__init_subclass__ 回填`。

加 `__set_name__` 能删掉那圈回填。**但收益就这么多** ——
注解仍只能从 `__annotations__` 拿(`x: T = field()` 这个形态决定的,dataclasses/attrs 同款),
`_collect_fields` 不会消失。

**真正的收益在别处**,对标 Palantir 的 `Employee.properties.firstName`(返回类型元数据对象):

- 类属性访问 `Goal.area` 直接给出 `Field` → `schema.py` 与(将来的)过滤器可以引用 `Goal.area`
  而非字符串 `"area"`,**拼错在 import 期就炸**(今天是 `cls.__fields__["area"]`,字符串键)
- `__get__` 是 `BrokenRef` 解引用的天然挂点,比现在在 `_resolve_row` 里做更靠近声明

**代价要认**:`Field` 一旦是 data descriptor,`_assign` 的 `setattr` 全部路由过去,`__init__` 路径要重写。
**建议:只加 `__set_name__`(非描述符也会被 `type` 调用),类属性访问那步留到 link 一等化时一起做。**

### 9.4 `writes=` 已经是 `@Edits`,差一道闸

Palantir 的 `@Edits(Employee)` 声明**这个函数动哪些 object type**,
docs 说它提供 "provenance information, which the actions may use to enforce permissions",
并**强烈建议永远写上**。

OC 的 `@write(..., writes=(), revalidate=())` 已经是同一件事的两半:
`writes` = 爆炸半径,`revalidate` = 写后对账。但 `writes` 默认空元组,
**没人强制它与实际写入一致**。补一条结构闸:

> **`@write` / `@transition` / `@append` / `@amend` 实际触及的 `Citizen` 类必须 ⊆ `writes ∪ {target}`,
> 超出即结构错误。**

反射器手里有 `Manager.__owns__` 与 `target`,材料齐了。

另:Palantir 明确规定 **`@Query` 不许与 `@Function` 同时用**——互斥靠文档约束。
OC 用单个 `__kind__` 属性编码,**物理上不可能标两次,比它干净**。这条别动。

### 9.5 基数编码进方法名(等 link 一等化时用)

Palantir 强制区分:

```
employee.manager.get()          1-to-1 / many-to-1 —— 可能 undefined
employee.reports.all()          1-to-many          —— 无则空数组
employeeSet.searchAroundToX()   集合级遍历,docs 明说 "avoids expensive in-memory loading"
```

对照 OC:

```python
@derived
def goals(self): return [g for g in Goal.all() if g.area is self]
```

**每个实例一次全表扫**;`@compile review()` 遍历 areas 再摸 `.goals` 就是 O(n²)。
数量级上今天无所谓(几十条),但两个**命名**教训现在就该定:

1. `.get()` / `.all()` 的分工写进约定,调用方不会把单链接当集合用;
2. **集合级遍历要有名字**,否则一等化 link 之后大家还是会在 `@derived` 里写全表扫。

### 9.6 过滤器 DSL:两种形态,OC 只能选一种

```typescript
// TS —— 字典 DSL,JSON 可序列化
.where({ restaurantName: { $startsWith: "foo" } })     // $eq $lt $isNull $containsAllTerms $and $or $not
```
```python
# Python —— 运算符重载
.where(X.object_type.restaurant_name.starts_with(['foo']))
.where(X.object_type.number_of_reviews > 50)           # & | ~
```

**OC 通道恒为 MCP,只能走 TS 那种。** 运算符重载在 function call 边界上表达不了。

`keys(**where)` 今天只支持精确匹配(`domain/citizen.py:330`),这是对的极简版;
**升级路径是 `{field: {"$op": value}}`,不是 Python 运算符。现在写死这条,能省一次返工。**

### 9.7 `status` / `visibility` 三档 —— 对 disclosure plane 直接有用

Palantir 的 property metadata 上有两个 OC 没有的轴(见 §2.1):

| | Palantir | OC 今天 |
|---|---|---|
| `status` | `active` / `experimental` / `deprecated`,**schema 级** | `Goal.status` 是**数据**;装饰器上有 `status="implemented"` 但只用一档 |
| `visibility` | `prominent` / `normal` / `hidden`,**显著度** | `visibility="scoped"/"founder"` 是**谁能看**(权限) |

OC 在 `domain/manager.py:84–86` 已经把 `visibility`(有权看)与 `audience`(给谁看)分清楚了。
Palantir 的 `visibility` 是**第三根轴:有多显眼**。

**具体价值**:OC 的 L1 现在是"所有通过 gate 的方法都列出来",常驻预算 O(域数) 但**域内无节制**。
加一档 `prominence`,可把很少用的方法降到"L1 不列、L2 可调",**不必删除**。比再加一个 gate 灵活。

---

## 10. 明确不该抄

### 架构层

1. **数据集成机器。** Palantir 的 ontology 存在的理由是把 ERP/CRM/传感器**几十个异构源**调和成一份表示。
   OC 的声明源是**创始人手写的 YAML,单一作者**。"digital twin / 消歧 / 主数据"整套价值命题在 OC **不成立**,
   别引入映射层。
2. **微服务拆分(OMS/OSS/Funnel/Actions)。** 那是给横向扩展和万级吞吐用的;
   OC 的硬约束是 **stdlib + PyYAML,零新依赖**,方向正相反。
3. **GUI-first 的 Ontology Manager。** Palantir 是配置产品、代码二等;
   OC 的 `model.py` 即真相更强,别退回 YAML/GUI 配。
   (**cell-level 强制标记**同理:一人 + 若干手,`visibility` + `profile` 够了。)

### 实现层

4. **Python OSDK 的 `__rid` / `__primaryKey`。** 双下划线**前缀**在类体内触发名字改写(`_Cls__rid`),
   这是为模仿 TS 的 `$` 硬套过来的,**不是 Python**。要同款语义就用 `pk` property 或单下划线。
5. **`client.ontology.objects.ExampleRestaurant.where(ExampleRestaurant.object_type.restaurant_name...)`。**
   名字重复三遍,`object_type` 中缀是纯噪音,`starts_with(['foo'])` 收列表只为对齐 TS。
   这是 **codegen 吐出来的 API,不是人写的 API**。OC 的 `Area.keys(status="active")` 比它好。
6. **camelCase ↔ snake_case 自动映射层。** OSDK 把 `restaurantName → restaurant_name`,
   顺带把 `eMail` 搞成 `e_mail`。**任何名字转换层都在制造"一件事两个名字"**,
   正面违反 citizen-object-model §10.1。OC 的「工具名 = 方法名,无映射表」(§10.8)是这一局 OC 赢。

---

## 11. OC 已经比它强的三处(写进不变量,别被"对齐"掉)🟡

1. **`__kind__` 单属性编码方法 kind**,物理上排除了 Palantir 要靠文档约束的装饰器互斥。
2. **`Field.write_locked` 把三个 flag(`founder_only` / `transition_only` / `server_managed`)
   合成一个判据**,并在 docstring 里写明"别在各处分别查三个 flag"(`domain/field.py:205–213`)
   —— Palantir 的 action parameter 模型是散的。
3. **`visibility`(有权看)与 `audience`(给谁看)显式分离**(`domain/manager.py:84–86`)。
   Palantir 只有前者;后者在它那儿是 agent 工具配置里的
   "specify accessible properties **to make queries more token-efficient**"
   —— **同一个发现,它当性能优化,OC 当第一性原理。这是 OC 整套设计里最领先的一处。**

---

## 12. 建议动手顺序与开放问题 ⚠️

| # | 事 | 规模 | 依据 |
|---|---|---|---|
| 1 | `__init_subclass__` 加保留字断言 | 5 行 | §9.1 |
| 2 | `@write` 系列加 `gate=` | 小,接现有 `__gate__` | §8.3 |
| 3 | `writes=` 的结构闸(实际写入 ⊆ 声明) | 小 | §9.4 |
| 4 | 主键归位成带 `is_key` 的 `Field` | 中,**净删代码** | §9.2 |
| 5 | `Field.__set_name__` | 小 | §9.3 |
| 6 | **Link type 一等化** + `.get()`/`.all()` 命名约定 | 大,需设计章节 | §8.1 §9.5 |
| 7 | **Interface / 多态** | 大,**依赖 6** | §8.2 |
| 8 | `prominence` 第三轴进 disclosure plane | 中 | §9.7 |

1–5 可直接落进 [`../design/citizen-object-model.md`](../design/citizen-object-model.md),不需要新 ADR。
6–7 相互咬合(link 一等化之后 interface 才有意义:可以对"所有 `Trackable` 沿 `blocks` link 遍历"),
建议合成一份设计增量或一条 ADR。

### 开放问题(本文没答)

- **命名**:"Ontology" 在学术界指 OWL/RDF + 推理机,Palantir 的**不是那个**。
  若把「一级公民」改叫 ontology,必须在设计文档里钉死是哪一种。
  ⚠️ 本文倾向:**概念上采用三层切法,名字仍叫一级公民**;"ontology" 留给对外表述。
- **Dynamic 层是否要显式化。** OC 的策略(`founder_only` / `visibility` / `gate`)现在散在
  语义层与动力层里。拎成第三层的收益尚未评估。
- **Object set 是否要一等化。** Palantir 的 object set 有 static / dynamic 两种定义、可组合;
  OC 的 `@compile` 每次返回一次性 list,agent 拿不到稳定句柄做分页与细化。**未估算收益。**
- **Schema 变更评审(Proposal)。** OC 靠 git PR;是否需要针对 `model.py` 变更的专门闸,未决。

---

## 13. 源(全部 2026-08-11 访问)

**官方文档**
- [Ontology · Overview](https://www.palantir.com/docs/foundry/ontology/overview) ·
  [Core concepts](https://www.palantir.com/docs/foundry/ontology/core-concepts)
- [The Ontology system(Architecture Center)](https://www.palantir.com/docs/foundry/architecture-center/ontology-system)
- [Object and link types · Types reference](https://www.palantir.com/docs/foundry/object-link-types/type-reference) ·
  [Property metadata](https://www.palantir.com/docs/foundry/object-link-types/property-metadata) ·
  [Type classes](https://www.palantir.com/docs/foundry/object-link-types/metadata-typeclasses)
- [Action types · Overview](https://www.palantir.com/docs/foundry/action-types/overview)
- [Functions · Overview](https://www.palantir.com/docs/foundry/functions/overview) ·
  [Decorators](https://www.palantir.com/docs/foundry/functions/decorators) ·
  [Objects and links](https://www.palantir.com/docs/foundry/functions/api-objects-links) ·
  [Ontology edits](https://www.palantir.com/docs/foundry/functions/edits-overview)
- [Object backend · Overview](https://www.palantir.com/docs/foundry/object-backend/overview)
- [AIP architecture overview](https://www.palantir.com/docs/foundry/architecture-center/aip-architecture) ·
  [AIP Agent Studio · Tools](https://www.palantir.com/docs/foundry/agent-studio/tools)
- [Ontology SDK · Overview](https://www.palantir.com/docs/foundry/ontology-sdk/overview) ·
  [TypeScript OSDK](https://www.palantir.com/docs/foundry/ontology-sdk/typescript-osdk) ·
  [Python OSDK](https://www.palantir.com/docs/foundry/ontology-sdk/python-osdk)
- [Ontologies · Proposals](https://www.palantir.com/docs/foundry/ontologies/ontologies-proposals) ·
  [Branching the ontology](https://www.palantir.com/docs/foundry/ontologies/branching-ontology)
- [Object permissioning · Overview](https://www.palantir.com/docs/foundry/object-permissioning/overview) ·
  [Mandatory control properties](https://www.palantir.com/docs/foundry/object-link-types/mandatory-control-properties)

**官方 blog**
- [Ontology-Oriented Software Development](https://blog.palantir.com/ontology-oriented-software-development-68d7353fdb12)

**本仓交叉验证的文件**
- `domain/citizen.py`(782 行)· `domain/field.py`(350)· `domain/manager.py`(461)·
  `domain/operation.py`(264)· `domain/schema.py`(245)· `{architecture,context,goal,infra,project,team,workitem}/model.py`
</content>
</invoke>

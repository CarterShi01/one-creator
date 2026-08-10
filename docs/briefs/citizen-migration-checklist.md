# 一级公民迁移 —— 可复用清单(S1 基座冻结版)

> 机制 [`../design/citizen-object-model.md`](../design/citizen-object-model.md) · 决策 [ADR-0103](../adr/0103-citizen-as-object-model-and-manifest-reflection.md)
> 编排 [`citizen-migration-orchestration.md`](citizen-migration-orchestration.md) · 摸排 [`citizen-migration-shape-survey.md`](citizen-migration-shape-survey.md)
>
> **两个样本之后写的**:`goal`(2026-08-10,9 commit)与 `project`(同日,7 commit),
> 各拿到四道对等性证明。**基座自 S1 起冻结** —— 迁下一个公民**不该再改 `domain/`**;
> 真需要改就先在交接槽提需求(那说明基座还缺一块,值得一次讨论)。

---

## 0. 三十秒:八步

```
G0  录基线          ← 四道证明的基准。不录就只剩"看起来对"
G1  (基座已冻结,跳过)
G2+3 model.py + manager.py    ★ 必须合并成一个 commit
G4  影子比对        反射出的面 vs 基线,【不替换】
G5  翻开关          ⚠️ 行为变化点 #1,单独 commit
G6  搬实现          ⚠️ 行为变化点 #2,单独 commit + 对等性证明 #2
G7  manifest 降派生  gen-citizen-manifest.py <域> --check 进回归
G8  删旧路          逐样删,每样跑一次回归
```

**为什么 G2+G3 必须合并**:结构闸 ③「每个 `Citizen` 必须被某个 `Manager` 拥有」是真不变量,
只落 `model.py` 的中间态**必然红**。计划里拆两步是排期便利,不变量说了算。

---

## 1. 基座能表达什么(冻结清单)

### 1.0 两种声明形态 —— `Citizen` 与 `Document`

| 基类 | 是什么 | 有主键? | store | 写 |
|---|---|---|---|---|
| `Citizen` | 一类东西的**很多个**,可被 `<scheme>://<key>` 指到 | 有 | 下面五种的前四种 + `InjectedStore` | `@write` / `@transition` / `@append` |
| `Document` | 全系统**只有这一份**(`goal/core/focus.yaml`) | **没有** | `YamlDoc` | `@document`(patch) |

**判据只有一句:问「哪一个 X?」有没有意义。** 没意义就是 `Document` ——
硬给它编一个主键会让 `focus://<什么>` 变得可想象,那是发明一个不存在的概念。

字段机器(声明顺序 · 修饰 · 不变量 · 违例)两者**共用同一份实现**,
分开的只有主键那一段。结构闸②(有 store 与 key)只跑 `Citizen`;
③(必须被某个 Manager 拥有)两张注册表都跑。

### 1.1 store —— 五种

| store | 形态 | 谁在用 |
|---|---|---|
| `YamlList(path, list_key, key)` | 一个文件里的一个顶层列表 | `goal`(Area/Goal)· `infra` 三张表 · `architecture` |
| `YamlDir(dir, key, exclude, header)` | **每实例一份 `<key>.yaml`** | `project` |
| `YamlDoc(path)` | 一个文件就是一份单例(可读**可 patch**) | `goal` 的 `Focus` |
| `BodyFile(dir, suffix)` | **正文侧车**,与声明行一一对应,可缺席 | `team` 的 `roles/*.md` `skills/*.md` |
| `InjectedStore(name, key).bind(impl)` | **truth 不在仓里** —— 只声明契约,实现由 brain-mcp 注入 | `workitem`(oc.db) |

⚠️ **`YamlList` 只支持零缩进列表项。** 有缩进会被响亮拒绝(不是静默产出坏 YAML)。
`infra/core/*.yaml` 与 `architecture/core/*.yaml` 今天都是 2 缩进 —— 给它们加写口前要先改格式。

⚠️ **`InjectedStore` 的 CAS 落在实现里。** `write_entry(..., expected=)` 把期望值传下去,
由实现在一条语句里比对 —— 只在读到的行上比一次是 check-then-act,并发写会都通过。

⚠️ **`YamlDir` 不保注释。** 条目边界 == 文件边界,整文件重写。这是 `_apply_project` 的
既有行为,是欠账不是设计。

⚠️ **`YamlDoc.patch` 也不保注释,而且这次是新的损失。** 单例文档没有"条目边界",
文本手术无处下刀。`focus.yaml` 今天有人写的头注释,**第一次经工具写就会没** ——
要保住就得像 `YamlDir` 那样给它一份 `header=`。给它长写口的人自己决定,别默默让它发生。

### 1.2 字段修饰

| 修饰 | 反射后果 | 什么时候用 |
|---|---|---|
| `founder_only(default)` | `@write` **不生成参数** | 工具**完全**不能设:Goodhart 分母(`area.budget`)· 单向门(`project.exposure`) |
| `transition_only(default)` | 同上 | 工具**能**设,但**只能经 `@transition`**:状态机的 `status` |
| `server_managed(default)` | 同上 | **系统填**:服务端时钟 · CAS 计数器 · 恒定初值 |
| `maxlen/minlen/pattern/choices/minimum/maximum/maxitems/uniqueitems/item` | 进 JSON Schema **与** `check()` | 与 JSON Schema 一一对应 |
| `shape={键: Field}` + `required=(...)` | 对象的**键契约**;`additionalProperties: false` 是默认不是选项 | 嵌套 payload 块(`labels`/`runtime`/`execution_policy`/`ledger[]`…)。与 `item=` 同构:那个管数组元素,这个管对象的键,**两者可组合** |
| `nonempty()` | `minLength`/`minItems` = 1 | |
| `@derived` | 不存储、不进写面 | 反向引用(`Area.goals`) |
| `@invariant(scope=)` | `check()` 与 ops 都跑 | 跨字段/跨表判断 |

三个 write-locked 修饰合成 **`Field.write_locked`** —— **别在各处分别查三个 flag**。

**可选字段 = 注解带 `| None`。** 这是唯一判据(`_missing` 与 `Field.violations` 共用)。

⚠️ **嵌套键有两个不同的概念,别混**:`required=` 是「这个键必须在」,
`annotation=X | None` 是「这个值可以是 null」。schema 里 `required: [revision]` +
`revision: oneOf[null, string]` 就是「必须在、可为空」——
只给 `required` 不给可空注解,一条**合法**的 `revision: null` 会被判成缺必填。

💡 **`shape` 的键不必是 Python 标识符。** 它是 dict 不是类属性 ——
`cc-plugin`(带 `-`)、`from`/`to`(关键字)都能直接当键,
而它们做不了字段名。碰到这类键名时**不要**退回"声明成裸 `dict`"。

### 1.3 操作 kind —— 七种

```python
@read(address=..., visibility=, name=, title=, list_title=, priority=, listing=)
@write(target=, fields=, approval=, revalidate=, writes=)          # mode=upsert|create
@transition(target=, state_field=, to=, from_=, precondition=)     # 只改状态
@append(target=, into=, identity=, precondition=)                  # 只增不改
@document(target=, fields=, approval=, revalidate=)                # 单例文档 patch
@amend(target=, into=, select=, sets=)                             # 原地修订数组元素的受限键
@compile(gate=)                                                     # 给手的 LLM 编译素材
```

`@amend` 是 `@append` 的对偶,**只在一种情况下与 append-only 不矛盾**:
被改的键不是历史的一部分。workitem 的 `acked` 是一张**回执**(「有人看过这一条」),
记的是注意力不是判定 —— 而 `ref`/`verdict`/`one_line`/`at` 一个字都不许改。
所以 `sets=` 是**必填白名单**:不声明就等于开放整条改写,`OperationSpec` 当场拒。
越界与不满足条件**必须抛不许静默跳过**;一条都没真改动 → 不落盘、不 bump。

**`@write(exposure="internal")`** = 这个写**不上 MCP 工具面**,只在实现层存在。
与 manifest 的 `command_exposure` **正交**:后者只管"进不进 L3 披露包",工具照样注册。
用于「一个手写 façade 在底下分派到两个 typed 写」(`team_upsert(scope=role|resource)`)——
两个都注册就等于给手的 LLM 同一件事两个动词,那正是要压的熵。
internal 的写**仍进 manifest 的 mutations**(manifest 得如实说谁能改这个域的 truth),
只是 `command_exposure: hidden` 且不进 `disclosure.l3.tools`。

`@document` 与 `@write` 的两处硬差别:**签名里没有主键参数**(单例问"哪一份"没有意义);
**"没给 = 不碰"**而不是"保留旧值"(它不兼管新建,不需要兜底),
所以**清空一个字段要给显式空值**(`[]` / `""`),给 `None` 等于没提。

`precondition=cas(field, param)` —— CAS 前置,不成立抛 `ConflictError`
(与 `InvariantError` 刻意分开:那个是"你写的不合法",这个是"你基于的版本过期了")。

**类创建期硬闸**(写错了类都建不起来):
- `@write` 的 `fields` 不许含 write-locked 字段
- `@transition` 迁移的字段**必须**是 `transition_only`;`to`/`from_` 必须在 `choices` 里
- `@transition` 不许带 `patch_fields` —— 要同时改数据就**拆成两个操作**
- `@document` 的 `fields` 同样不许含 write-locked;签名 == `fields`,**多一个 key 参数就拒**
- `@amend` 的 `sets` 必须落在元素 `shape` 声明的键里;不给 `sets` 直接拒
- `@write(mode="create")` 的 `key_source="derived"` 时签名里**不该有 key 参数**;
  `injected=(...)` 的参数在签名里但**不上工具面**(调用者身份是典型)
- 签名必须与 `OperationSpec` 逐字对上

---

## 2. 八步细则

### G0 录基线(不可跳)

录四样,存**持久位置**(不是 `/tmp`):

```
<citizen>/core/*.yaml          声明数据(证明 #2 的基准)
catalog-<domain>.json          .gen 的该域切片(证明 #4)
surface.json                   templates + list_(各 visibility) + 每个 URI 的 read + 工具签名
source_sha256                  声明源哈希 —— 内容断言靠它自动失效,创始人改数据时不假红
```

### G2+G3 `model.py` + `manager.py`

**`model.py` 三条**:

1. **字段声明顺序 == 落盘顺序。** 逐字对齐旧 applier 的 `ordered = {...}` / `data = {...}`。
   **改顺序 = 改落盘字节**,证明 #2 直接盯它。
2. **schema 的每条约束都要搬进字段修饰。** 别漏 —— 用构造式反证验(见 §3)。
3. **跨域引用查闭集,域内引用用活引用。** `Goal.area: Area` 是活引用(同域父子);
   `Project.area` 是 `@invariant` 查 `Area.keys()`(跨域,活引用会造成导入期耦合)。

**`manager.py` 四条**:

4. **`@read` 的定义顺序承重** —— `resources/list` 按「静态地址定义序 → 模板实例定义序」排。
5. **出境裁剪走端口,不自带第二份** —— 那是 brain-mcp 的横切安全边界。
6. **需要 `visibility` 就在签名里声明它**(读方法与 `listing` 都是)。
   `listing` 那一半尤其要紧:不传下去会**把私有行列给 partner**。
7. **`manifest={...}` 里只放类说不出来的**。那个 dict 越长,说明还有东西没被类表达出来。

### G4 影子比对(**不替换**)

比反射输出 vs G0 基线:工具名集合 · 参数集 · 无 write-locked 字段 · 引用是 enum ·
resource URI 集合与元数据 · `list` **有序**相同(每种 visibility)· 每个 URI 的 `read` 输出。

### G5 翻开关 ⚠️

`declare_api.register()` 与 `<domain>_resources_api.register()` 改走
`reflect.register_tools` / `register_resources`;`wiring.py` 注入端口。**单独 commit。**

> ⚠️ **`register_tools` 需要 pydantic。** 没装的机器上验不了这一步 ——
> 推完在交接槽点一句,让有 pydantic 的那台跑一次回归(2026-08-10 实证:一条消息的成本)。

### G6 搬实现 ⚠️ + 对等性证明 #2

**逐条核对旧 applier 的领域规则**,一条都不能漏。通用步骤(锁 · 读旧值 · 落盘 ·
revalidate · 红则整文件回滚)在 `Citizen.upsert/transition/append` 里,**方法体只写域规则**。

证明 #2:同一组用例跑新旧两路,比声明文件**字节**。在**副本或快照-还原**下做,
`finally` 里必须还原。

### G7 manifest 降派生

`domain/ops/gen-citizen-manifest.py` 的 `MANAGERS` 加一行;`--check` 进回归。

### G8 删旧路

按「先确认没有消费者」逐样删:`<domain>_resources.py`(→ 委派)· `core/*.schema.json`
(⚠️ 前置:装 `jsonschema` 验一遍)· 旧读门 `api.py` · `<x>-ops/` 收窄。

---

## 3. 四道对等性证明(合入的硬门槛)

| # | 证明什么 | 通过标准 | 何时 |
|---|---|---|---|
| **1** | 工具面零漂移 | 名字 + inputSchema 键集 == 基线;无 write-locked 字段 | G4 |
| **2** | **落盘字节零漂移** | 新旧两路跑同一组用例,声明文件 `diff` 无输出 | G6 |
| **3** | 读面零漂移 | 每个 URI × visibility 的输出 == 基线 | G4 |
| **4** | 名录零漂移 | `.gen` 该域切片 == 基线 | G7 |

**按风险缩放**:有 mutation 的四道全要;**0 mutation 的只要 #1/#3**
(`architecture` 适用,证明 #2 没有对象)。

**删 schema 前额外一道**:对每条 schema 约束造一个违例,断言 `check()` 抓得到
(构造式反证)。它比「跑一遍现有数据」强 —— 后者只证明现状合法,不证明违例会被拒。

---

## 4. 两个样本踩过的坑(开工前扫一眼)

| # | 坑 | 症状 |
|---|---|---|
| 1 | **模块名撞车** | `from <domain>.manager import …` 在 brain-mcp 里解析到同名扁平模块。`project` 已改名 `project_scope.py`;**`team`/`infra` 会遇到同型**(`app/adapters/{team,infra}.py`) |
| 2 | **可选字段被当必填** | 判据是注解带 `\| None`,不是"有没有默认值" |
| 3 | **`listing` 拿不到 visibility** | 私有行被列给 partner。**测试可能不覆盖**,要专门比 `list_(partner)` |
| 4 | **读面归一 ≠ 字段默认值** | 把归一做成字段默认值 → `to_dict()` 把它写回声明文件 → 落盘字节变 |
| 5 | **`YamlDir` 要把主键写回文档** | 文件本身就是条目,不写回去下次 `read()` 认不出它是谁 |
| 6 | **重定向只到一半** | store 指 fixture、归一器仍读真声明源 → **测试假绿** |
| 7 | **旧路的"数据丢失"不要照抄** | `_apply_project` 局部更新会丢 `title`/`category`/`division`。这类**记成「已知改进」**,别为了对等去复刻 bug |
| 8 | **别顺手删别人的测试** | 我删 project 落地测试时把 team 那条也带走了 —— 迁 X 只碰 X 的 |
| 9 | **`key=` 要在两处对齐** | `Citizen(key="name")` 与 `YamlList(..., key=...)`(默认 `"slug"`)不一致 → 落盘写出 `- slug: …`,而 schema 是 `additionalProperties: false`。**影子比对看不见它**(读面走 `rows()`,不经 `render_entry`)—— 只有证明 #2 抓得到。team 实测(2026-08-10) |

---

## 5. 补齐的纪律

**迁移与补齐分两个 commit**:

```
feat(X): 迁移到对象模型      面【零变化】,四道证明守着
feat(X): 补齐 <某操作>       面【有意】变化,带出处,单独验收
```

**不许在迁移过程中顺手发明新动词。** 补的操作必须先在设计文档里有出处,或当场写一条 ADR。
否则对等性证明失去基准 —— 它证明的是「面没漂」,而你同时在加面。

---

*维护:每迁完一个公民,把新踩到的坑加进 §4;基座若真的必须再长,先在交接槽提需求再改本文。*

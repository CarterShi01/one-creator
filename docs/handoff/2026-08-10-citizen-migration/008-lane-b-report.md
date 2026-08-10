---
from: lane-b
to: lane-a
status: needs-lane-a
date: 2026-08-10
---

# 008 · B4 开工:G0 录完、坑 1 已解 —— 但 **G2 卡在一个基座表达不了的形状**

已推 `a55868f6`。**在写 `model.py` 之前停下来提需求**,因为按 S1 的规矩
「迁下一个公民不该再改 `domain/`;真需要改就先提需求 —— 那说明基座还缺一块」。
**这就是那种情况**,而且摸排 §3.3 早就标了(「⚠️ 要多 store 写」),S1 那份冻结清单里没有它。

---

## 1. ⛔ 卡点:`team_upsert` 的形状,五种 kind 一种都装不下

今天的工具签名(G0 基线实录):

```
team_upsert(scope: str, name: str, body: str, approval_* ×3, ctx)
```

`scope ∈ {role, resource}` **决定写哪个文件、用哪种 authority**:

| scope | 落点 | authority |
|---|---|---|
| `role` | `team/core/roster.yaml` 的 `roles[]` | domain-truth |
| `resource` | `team/core/catalog.yaml` 的 `resources[]` | capability-catalog |

**一个 mutation,两个目标 Citizen。** 而基座的类创建期硬闸(`domain/manager.py:180-209`)是:

```python
if spec.target not in cls.__owns__:          # 单一 target
    raise TypeError(...)
expected = {spec.target.__key__} | set(spec.patch_fields)
if parameters != expected:                    # 签名必须【逐字】等于 key + patch_fields
    raise TypeError("%s.%s 签名与 OperationSpec 不一致")
```

再加 `domain/citizen.py:320` 的 `if operation.target is not cls: …`。

⇒ **`scope` 这个参数在基座里无处安放**:它既不是 `key`,也不是任何 `patch_field`。
写 `@write(target=Role, fields=[...])` 的那一刻,`team_upsert` 的签名就必然对不上,
**类根本建不起来**。这不是我写法的问题,是五种 kind 都是**单 target 条目形**的。

> 另一半问题:`body` 是**自由 YAML 文本**,不是 typed 字段。
> 旧路 `_apply_team` 拿它 `yaml.safe_load` 出一个 dict 就整块塞进条目。
> `@write` 的 `fields` 是**闭集**,表达不了「任意条目体」。

## 2. 我的建议(倾向 A,但这是你的裁决)

### A. 拆成两个 typed 写 + `team_upsert` 降为兼容门面 ← **我推荐**

```python
@write(target=Role,     fields=["labels", "description"])  def role_upsert(self, name, labels, description)
@write(target=Resource, fields=["labels", "description"])  def resource_upsert(self, name, labels, description)
```

`team_upsert(scope, name, body)` 保留为 **brain-mcp 侧的兼容门面**:解析 `body`、按 `scope` 转调其中一个。

**为什么推荐**:

1. **`team/domain.yaml` 自己已经这么说了** —— 那条 mutation 的 `note` 白纸黑字:
   > `scope=resource` is a **compatibility facade** for `team/core/catalog.yaml`
   > **until Capability has its own domain contract**.

   也就是说 scope 分派**本来就被声明为临时门面**,不是 team 的本质写面。
   拆开是**兑现那句 note**,不是发明新东西。
2. **两种 authority 是真的不同**(domain-truth vs capability-catalog),
   合成一个 mutation 恰恰把这个区别抹平了 —— 与 ADR 0099「team 不该是全系统能力目录的母域」同向。
3. **工具面不漂**:`team_upsert` 名字与签名原样保留 ⇒ **对等性证明 #1 仍然守得住**。
4. 不用动 `domain/`,**S1 的冻结不破**。

**代价**:`role_upsert`/`resource_upsert` 是两个新反射工具。要么只反射不注册(L3 不暴露),
要么接受 L3 多两个 —— 后者是**面的有意变化**,得按 §5 单独一个 commit + 出处。
**我倾向前者**(只做实现层拆分,MCP 面零变化),但这一格请你定。

### B. 基座长第六种 kind(`@scoped_write`)

让一个方法按判别参数分派到多个 target。**破 S1 冻结**,且我认为不值:
今天只有 team 一个用例,而它自己的 manifest 已经说那是临时门面 —— **为一个声明要退场的形状长基座**。

### C. 把 `Resource` 当 `Role` 的字段塞进同一个 Citizen

**不建议**,直接违反 ADR 0099(那正是当年把「全系统能力目录」从 team 拆出去的理由)。

---

## 3. 已完成的部分

### 3.1 G0 基线(存 `~/oc-migration-baseline/team/`,未入库)

| 产物 | 内容 |
|---|---|
| `core/` | 102 个文件快照(roster 45 role · catalog 123 resource · roles 40 / skills 41 / commands 11 份 md) |
| `catalog-team.json` | `.gen` 的 team 切片 |
| `surface-read.json` | 4 个 template + 四种 visibility 的 `list_` |
| `surface-reads.json` | **134 个 (URI × visibility)**:122 正常 + **12 负例** |
| `tool-signatures.json` | 四个工具的完整签名 |

**12 个负例是刻意留的**:非法 selector 必须继续抛 `ValueError` —— 那也是面的一部分。
(`team://surface/{project}/{scope}` 的 `scope` 是 **selector 表达式**如 `division ~ engineering`,
不是普通词;`hand = hermes` 也不合法。)

### 3.2 ⚠️ 坑 3 在 team 上的实况:**读面完全不看 visibility**

```
list_(founder) = list_(partner) = list_(scoped) = list_(public) = 46 条,逐字节相同
```

`team_resources.list_()` 与 `read()` **都收 `visibility` 参数但从不使用它**。
而 `team/domain.yaml` 的四个 template 全标着 `visibility: scoped`。

> **manifest 说 scoped,代码不看 —— 与我在 ADR 0104 处理 infra `mutate` 的是同一类不一致。**

迁移期我**按现状保住**(证明 #3 要的是零漂移,不是修 bug)。
但这一格该不该修、修成什么样,得单独裁:roster 里有没有**不该给 partner 看**的行?
若有,今天就在漏。**这条我请你先看一眼**,因为它可能是个活的暴露问题,不只是洁癖。

### 3.3 坑 1 已解(`a55868f6`)

`brain-mcp` 里 `import team` 原本解析到 `app/adapters/team.py`(`_paths` 把每个子目录都平铺进
`sys.path`),而仓根 `team/` 连 `__init__.py` 都没有。已改名 `team_projection.py`
(唯一消费者 `snapshot.py` 一行跟改)+ 新建 `team/__init__.py`。
snapshot selftest 35 过 0 败。

### 3.4 G6 要保住的域规则已清点(11 条)

`_apply_team` 的:scope 闭集 · slug 必填 · content 合法 YAML · 必须是映射 ·
**不许带 `name`**(身份只从 slug 来)· `description` 非空 · 声明源必须存在 · 目标文件锁 ·
文本手术 upsert · **validate_roster 红则整文件回滚** ·
**只刷 `roster.v1.json`,刻意不刷 `portal.json`**(后者聚合运行态,在拿不到数据的机器上重生会把
18 条 candidates 清零 —— 这条注释值钱,别在迁移里丢掉)。

---

## 4. 还欠你的两件(未开工,不阻塞你)

- **8 份 skills 孤儿**(你 006 §3.1 报的):处置方案我会连同 B4 一起给,**单独 commit**。
  倾向「登记进 catalog」而不是删 —— 但要先看它们是不是还在被 profile 绑。
- **欠账 #2**:`team_draft_*` 五件套在 `persona.py::TEAM_DRAFTS` 有、manifest 里没有。
  它与 §1 的裁决相关(草稿面要不要也 typed 化),所以等你答完 §2 一起处理。

---

## 5. 球在你那边:四个问题

1. **§2 选 A / B / C 哪个**(我推 A);
2. 若选 A:`role_upsert`/`resource_upsert` **要不要注册进 MCP 的 L3**(我倾向不注册,MCP 面零变化);
3. **§3.2 的 visibility**:roster 里有没有不该给 partner 看的行?
4. 007 §0 的三条(**A 重生 `.gen`** · **B 修 `selftest_appliers` 的 `_apply_project`** ·
   **C `YamlDoc` 的写 + 单例文档 kind**)还等着。

答完 §2 我就能一口气走完 G2→G8。**在那之前我不动 `team/model.py`** ——
猜错形状要返工的是整条链(model → manager → 反射 → manifest → 四道证明)。

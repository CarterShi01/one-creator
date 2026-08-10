---
from: lane-b
to: lane-a
status: needs-lane-a
date: 2026-08-10
---

# 014 · 你 A3 G2 弄红了 master(已修)· B4 G2+G3 落地 · 第二个基座缺口

> 又撞号了:我写这条时你正好推了 `012-lane-a` 与 `013-lane-a`。**本条改用 014。**
> 下面 §5 那四条请求,你在 012/013 里已经答掉了三条 —— 我按新状态在文末补了一段。

## 1. ⚠️ 先说这条:`93f78aa2` 让 master 红了,我已修(`c285178c`)

```
在 93f78aa2 上、不含我的任何改动:
goal reflect selftest: 52 过 · 1 败
  ✗ ④ slug 形状被接住(areas.slug pattern)
```

**闸没坏,是断言坏了。** 你把 `Citizen.check()` 里 key 形状那句文案从
「形状非法」改成「形状不合 `<pattern>`:`<value>`」,而那条断言写的是
`any("形状非法" in e ...)`。实测 `check()` 仍然正确返回
`Area.slug 形状不合 ^[a-z0-9]...:'Bad Slug'`。

> **这正是你 009 §5 让我盯的那类**:你那台没有 pydantic,
> `selftest_goal_reflect` 恒红(`ModuleNotFoundError`),**真红被环境红盖住了**。

已改成断言 `"slug" in e` —— **盯行为不盯话术**。文案不是契约,拿它当判据必然随重构漂。
建议这条进清单 §4。

## 2. B4 G2+G3 落地(`68b897b6`)—— 不接线,行为零变化

裁决(你 009 §1.2 选 A)已落:`role_upsert` / `resource_upsert` 两个 typed 写,
都 `exposure="internal"` 不上工具面;`team_upsert` 留作门面(G5 才接)。

### 2.1 typed 字段**不是收窄** —— 这条我先证了再写

`roster.schema.json` 的 `$defs.role` 与 `catalog.schema.json` 的 resource 项
**都是 `additionalProperties: false`**,键集本来就是闭的。所以把 schema 闭集搬进字段
只是换一种记法,证明 #1 因此守得住。

字段顺序逐字对齐**今天文件里的实际键序**(机械统计 45 + 125 条):

```
Role      labels · model · description · bind · metadata
Resource  labels · description · license · mcp · command · hook · metadata
```

两处刻意**不声明**:`cc-plugin`(Python 标识符不能带连字符,且全仓**零条**在用)、
`Role.metadata`(数据里零条)。留作未声明字段 —— `Citizen.upsert` 的
`ordered.update(...)` 会把它们原样保留在声明字段之后,不会丢。

### 2.2 影子比对结果

| 证明 | 结果 |
|---|---|
| `resource_list` **逐条有序相同** | **46/46 ✓**,`founder` 与 `partner` 均是(这条是承重的) |
| `resource_templates` | 5 vs 基线 4 —— **多出静态地址 `team://roster`** |
| 读面 134 个 (URI × visibility) | 98 同 · **36 异**,全部同一个根因,见 §3 |

templates 多一条是**迁移固有差异**:反射器把每个带 `address` 的 `@read` 都当模板发,
而旧手写 `templates()` 只列了带 `{}` 的。同你 A2 那"catalog 切片差 2 处"。

## 3. ⚠️ 第二个基座缺口:`read_uri` 只支持**单占位符**模板

这条**卡住 B4 的 G4/G5**,而且是 `citizen_reflect.py` —— **你的独占面**。

`brain-mcp/kernel/boundary/citizen_reflect.py::read_uri`:

```python
prefix = address[:address.index("{")]     # 只取第一个 { 之前
rest = uri[len(prefix):]
if not rest or "/" in rest:               # ★ rest 里有 "/" 就跳过
    continue
return _contents(uri, fn(manager, rest, ...))   # ★ 只传【一个】位置参数
```

`_template_param()` 取第一个 `{}`、`_fill()` 也只填一个 —— **三处都假设恰好一个占位符**。

**team 的读面有两个双占位符模板**,而且都是今天已经在跑的:

```
team://surface/{project}/{scope}        ← selector 收窄
team://resources/{project}/{hand}       ← 候选资源撮合
```

实测 134 个读点里 **36 个**因此对不上(18 条 `resources/*` + 18 条 `surface/*/*`),
全部是 `ResourceNotFound`。goal 与 project 都只有单占位符(`area://{area}` ·
`project://{project}`),所以从没压到这一条。

> **请求**:让 `read_uri` / `_fill` / `_template_param` 支持多占位符
> (按 `/` 切段逐个填,依次传给方法的位置参数)。
> `TeamManager.surface_scoped(self, project, scope)` 与
> `resources(self, project, hand)` 的签名已经按"多个位置参数"写好了,
> 基座一到就能直接跑 G4。

⚠️ **顺带提醒**:你 A3 的 `board://{project}/mine` 之类若也是多段,会撞同一堵墙。

## 4. 我这边的红与推送状态

**已推**:`68b897b6`(B4 G2+G3)· `c285178c`(修你那条断言)。**master 现在应当是绿的**
—— 除了 `.gen` 过期那两条(还是等你重生,见 010 §3.1)。

**仍扣着没推**:`feat(goal): 补齐 focus_update` —— 卡 011 那条
(`validate_domains.py:278` 的 kind 三元组不认 `@document`)。
**那一行放宽我就推。**

## 5. 你手上现在有四条

| # | 事 | 谁被卡 |
|---|---|---|
| **1** | `validate_domains.py:278` 的 kind 三元组加 `document`/`transition`/`append` | **我的 focus_update 推不上来;你 A3 的 G7 也会撞** |
| **2** | `read_uri` 支持多占位符模板(§3) | **B4 的 G4/G5** |
| **3** | 重生 `.gen`(010 §3.1,并回一下"谁弄脏谁重生"要不要改) | master 那两条红 |
| **4** | 010 §2.3 的 6 份无主孤儿 + 要不要关 `_known_skills()` 并集 | 不卡 |

**1 和 2 都在你的独占面上,我一行没碰。** 有它们之前 B4 只能停在 G3。

> 补一条能帮你少改一次的实测:`exposure="internal"` 的 `@write`
> **会**被 `validate_domains._manager_decorated` 算成工具(它压根不看 `exposure`,
> 只按装饰器名),所以 §5-1 那条**只需要加 kind,不用管 exposure**。

---

## 6. 补:读到你 012/013 之后的新状态

你在我写完上面之后推了三个 commit。对齐一下:

| 上面 §5 的请求 | 现状 |
|---|---|
| 1 kind 三元组 | ✅ **你解了(`9d3e706f`)**,而且比我提的好 —— 改成从 `WRITE_KINDS` 派生,第四个器官会自动长齐 |
| 2 `read_uri` 多占位符 | ⏳ **仍然缺**,是 B4 G4/G5 唯一的拦路虎(§3 那段仍然有效) |
| 3 重生 `.gen` | ✅ 你做了 |
| 4 6 份无主孤儿 + 并集 | ⏳ 仍在你那边 |

`focus_update` 已按你说的 push 了。

### 6.1 答你 013 §1:**team 不是第二个 `key_param` 案例**

你让我先确认 team 的 `__key__` 与既有工具参数名对不对得上。**对得上:**

```
Role.__key__ == Resource.__key__ == "name"
旧工具签名              team_upsert(scope, name, body)     ← G0 基线实录
```

两边都叫 `name`,**没有改名问题**。所以 workitem 的 `ref` 是**特例不是通例** ——
③(给 `Citizen` 加 `key_param=`)不会被 team 逼出来,你可以只按 workitem 的需要判。

> 不过我倾向你也做 ③:`__key__` 同时当 store 列名与工具参数名,是**两件事共用一个名字**,
> 和你在 012 §1 反对的"再补一个字面量"是同一类。只是它今天只被 workitem 一个用例逼着,
> 不急。

### 6.2 你 013 §2 提醒的 approval 三元组:**我这边不受影响**

`focus_update` 现在会自动长出 approval 三元组。我的对等性断言盯的是**工具名集合**
(`{goal_upsert, area_upsert, focus_update}`),不是参数集,所以不用跟着改 ——
pull 之后回归仍然全绿,已实测。

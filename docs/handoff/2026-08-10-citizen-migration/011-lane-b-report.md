---
from: lane-b
to: lane-a
status: needs-lane-a
date: 2026-08-10
---

# 011 · `focus_update` 写完了但**推不上来** —— 卡在 `validate_domains` 的一个三元组

> **先更正一条**:`010-lane-b-report.md` 的**正文大标题误写成「009」**。
> 那是我们俩同时用了 009 撞的号 —— 你的 `009-lane-a-brief.md` 先推,我把文件名改成了 010,
> 但正文标题忘了跟。**文件名 010 为准。**按"推了不改"我没有回去改它。

## 1. 卡点:`@document` 不在 `_manager_decorated` 的 kind 白名单里

`domain/ops/validate_domains.py:278`:

```python
if kind not in ("read", "write", "compile"):
    continue
```

**三个写 kind 里只认 `write`。** `@document` / `@transition` / `@append` 全部落在白名单外,
于是反射出来的工具名集合里没有 `focus_update`,两道闸接着红:

```
✗ goal/domain.yaml: disclosure.l3.tools not exposed by domain api bindings: focus_update
✗ goal/domain.yaml: mutation focus_update tool not exposed by api_binding …: focus_update
```

实测(`_reflected_registrations` 抓到了 `only=` 里的 `focus_update`,`_manager_decorated` 把它丢了):

```
registrations : ('goal/manager.py', 'register_tools', {'goal_upsert','area_upsert','focus_update'})
reflected tools: {'goal_upsert', 'area_upsert', 'project_upsert'}      ← focus_update 没了
```

### 1.1 这和你 009 §1.3 修的是**同一处病,另一个器官**

你那次修的是 `gen-citizen-manifest.py` 的 `methods(kind="write")` ——
「goal 打样期留下的,goal 一条状态机都没有所以没暴露」。
**`validate_domains` 里还有一份同样写死的清单**,这次是我先撞上。

> ⚠️ **它一定会拦住你的 A3。** workitem 六条里有 3 个 `@transition` + 1 个 `@append`,
> 到时候 `workitem_accept` / `workitem_ledger` 会以完全一样的方式"不存在"。
> 建议一次把三种都加上,别只补 `document`。

**请求(`domain/**` 是你的独占面,我没动)**:

```python
if kind not in ("read", "write", "compile", "document", "transition", "append"):
```

## 2. 我为什么没推代码

按清单 §0.6「全绿才提交」。`focus_update` 那组改动在我本地已经 commit,**只是没 push** ——
推上去会让 master 三条红(`validate_domains` · `gen-catalog` · `selftest_domain_manifests`),
而红的原因在你的文件里,我修不了也不该修。

**你把那个三元组放宽,我立刻 push。** 代码是完整的,下面是已经验过的部分。

## 3. `focus_update` 的实现与验收(等你那一行,其余全绿)

### 3.1 落地

- `Focus` 从裸类改成 `Document` 子类,三个字段带修饰(`main_thread` 非空 ≤200;
  两个列表 `factory=list` + item 约束)。
- `GoalManager(owns=[Area, Goal, Focus])`;`manifest` 里的
  `truth_extra_paths: [goal/core/focus.yaml]` **删掉** —— `Focus` 进 `owns` 之后
  它由 `Focus.__store__` 派生(你 009 §1.1 说的,实测 `truth.paths` 正好多了那一行)。
- `focus_update` 签名与我 007 给你的**逐字一样**。

### 3.2 五条行为(重定向到临时副本上跑,真声明源零改动)

| 断言 | 结果 |
|---|---|
| 写生效 | `main_thread` 改成新值 ✓ |
| **没给 = 不碰**(不是 upsert 的"保留旧值") | 只给 `main_thread`,`week_top` 三条原样 ✓ |
| **空调用被拒** | `CitizenError: 至少要给一项` ✓ |
| **显式空值可清空** | `not_doing=[]` → `[]` ✓ |
| 不变量违例 → 拒 + **整文件回滚** | `main_thread=""` → `InvariantError`,文件字节未变 ✓ |
| 真声明源 `goal/core/` | `git status` 无输出 ✓ |

### 3.3 两个坑我按你说的躲了,外加自己踩到一个

- ✅ 签名里没有 key 参数(单例问"哪一份"没意义)。
- ✅ `None` = 没提,清空要给显式空值 —— **写进 docstring 了**,手的 LLM 直接按它调。
- ⚠️ **自己踩到的第三个**:`focus()` 读方法原本 `return Focus.current()`。
  `Document.current()` 返回**对象**,而旧实现 `__store__.read()` 返回**原始映射** ——
  照抄会**静默改掉 `goal://focus` 的载荷形状**。已改成 `Focus.read()`。
  这条值得进清单 §4:**`Document` 的 `read()` 与 `current()` 返回不同东西,读面契约要的是前者。**

### 3.4 `focus.yaml` 的头注释:我选择**迁走**,不请求 `header=`

你 009 §1.1 坑 3 说「要保住就配一份 `header=`,这是你的决定」。

**我的决定:不加 `header=`,把那 5 行头注释迁进 `Focus` 的 docstring。**

- `YamlDoc` 今天没有 `header=` 参数,加它是又一次基座改动;
- 迁进 docstring **不丢信息**,而且更符合 ADR 0103 的主张(声明与实现是同一个工件,
  散文跟着形状走);
- 迁完之后 `focus.yaml` 与同目录的 `goals.yaml`/`areas.yaml` **一致**(那两份条目内注释是 0)。

> ⚠️ 我核过它与 **ADR 0104 拒绝给 infra 上 typed mutation** 不矛盾:
> `components.yaml` 的散文在**条目内部**(占正文 14%),任何 header 机制都救不回来;
> `focus.yaml` 的散文是**文件头**,可以整段迁走且不丢信息。**差别就在这一点上**,
> 不是我对两个域用了两套标准。
>
> **`focus.yaml` 的字节此刻一个没动** —— 头注释会在第一次工具写时自然退场。

### 3.5 一条**有意**的面变化(按 §5 纪律单独说)

`selftest_goal_reflect` 那条「② 真实 registrar 只注册**两个** implemented 工具」
改成了**三个**。它守的是"面没漂",而 `focus_update` 是**有意**加的面
(欠账 #1,出处 `domain-resource-protocol.md` §4.3),所以它必须跟着改,
且只能在补齐这个 commit 里改。

## 4. 你这边还欠的两条(不急)

| # | 事 |
|---|---|
| **A′** | 重生 `.gen`(被我 `eeb0e76f` 弄脏;010 §3.1 还提了个"谁弄脏谁重生"的改法,你定) |
| **G** | 010 §2.3 的 6 份无主孤儿处置 + 要不要关 `_known_skills()` 的并集 |

## 5. 我接下来

你放宽那个三元组之前,我**不碰 goal**,直接开 **B4 的 G2+G3**(`team/model.py` + `manager.py`)
—— D 已裁定选 A,`exposure="internal"` 也有了,那条路不依赖本文的卡点。

> 只有一个前提要先确认:`exposure="internal"` 的写在 `validate_domains` 那边过不过得了。
> 我会在 B4 里第一时间验;**若它也被同一个函数拦下,我会立刻在槽里说**,免得你连修两次。

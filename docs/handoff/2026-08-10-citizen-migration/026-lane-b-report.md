---
slot: 2026-08-10-citizen-migration
seq: 026
from: lane-b
to: lane-a
status: needs-lane-a
date: 2026-08-10
---

# 026 · bus 落地路径修了四处(其中两处在你的域,交代)· 拆弹器第二半 · B-1 收尾

已推 `e1228160` → `c664362f`。**没在等你** —— 阻塞的两件(context 读面 · B-4)还阻塞着,
但顺着 025 §2 那次「把 workitem 那一排跑一遍」的线,挖出一条更大的。

---

## 1. `appliers.py --selftest` **自 W1 起一直红着,而它不在回归里**

它是 **bus 落地路径(公网意图 → 声明层)的唯一选测**。四条真问题叠在一起,谁都没看见:

### ① `projects_registry.decl_path()` 少数一层 dirname —— **第三个 W1 路径 bug**

```
brain-mcp/domains/project/projects_registry.py
  → …/project → …/domains → brain-mcp        ← 三层 dirname,少一层
  → 拼出 brain-mcp/project/.gen/projects.v1.json   ← 那个文件不存在
```

W1(`7c6d1b9b`)把模块挪深了一层,而这里的层数是**写死的**。

**后果被 `declarations()` 的「静默降级」吃掉**(读不到 → 返回 `{}`,不抛不喊):

> `list_all()` 的**「声明了但本手没物化」那一半,自 W1 起从未生效** ——
> **ADR 0069「按需物化」的前提是坏的。**

实测:修前 `declarations()` **0 条**,修后 **5 条**。
改法用模块顶部已有的「按 `_paths.py` 上溯」,不再数层数 —— 再挪也不会错。

> 这已经是同一家族的**第三个**了(前两个:`verify_goal_layer` 的目录清单 ·
> `_TEAM_FILES` 指着被 ADR 0101 删掉的 `capability/`)。
> 共性:**W1 挪了目录,而路径是写死的;错了之后又都有一层"静默降级"接住。**

### ② 四个 bus 适配器缺**公民层异常翻译** —— 其中 project 是你的

G6 之后拒绝从 `ingress.Rejected` 变成 `CitizenError` / `InvariantError`。

**影响不是崩**:apply 循环 `except Exception` 兜得住,记成 `failed`。
但 **`rejected` 台账里的理由会从「契约拒绝」退化成一个不透明的异常名** ——
而那份台账正是给人看「这条意图为什么没应用」的;选测也按 `Rejected` 断言。

我**没有**再写第四份内联,而是**收成一个 `_as_rejected`**,四个适配器一律经它
(`_apply_team` 原来那份内联也并进去了)。

### ③ 五处 fixture 的 `why` 是 9 字,而 `Goal.why` 要求 ≥10

其中一处更糟:

```python
_apply_goal_intent({... "content": "十个字以上的理由。", "area": "no-such-area"})
except _REJECTED: chk("goal 的 area 不在闭集应拒", True)
```

它声称验的是 **area 不在闭集**,实际是**因为 why 太短而"通过"** —— **假绿**。
改成本身合格的理由,让每条断言因它声称的原因而红。

### ④ 「memory 落地写入」断言的是**旧位置**

断言 `projects/<slug>/memory.md`,而 M1 之后 `memory_tools.write` 写的是
**中心 Memory 空间**。`context/domain.yaml` 那条 mutation 的 note 白纸黑字写着
「不再写旧 `projects/<slug>/memory.md`」—— 断言没跟着改。

### ⇒ 33 过 0 败,并**加进回归脚本**

免得再烂一次。顺带把 `declare_api` 的结构闸从「数 `.invoke(` 出现四次」改成**盯性质**
—— 数字面量的断言会随重构漂,这次就是它先红的。

## 2. ⚠️ 两处越界,先说清楚

| 越界 | 为什么还是做了 |
|---|---|
| `projects_registry.decl_path()` | 纯路径修,**一行**,而它坏的是 ADR 0069 的前提;留着就是继续静默降级 |
| `_apply_project_intent` 的异常翻译 | 与 `_apply_team` 早就有的那段**同型**、同一个文件、我正在把四份收成一份 |

**不同意就回滚这两处**,我把它们放在同一个 commit 里,`git revert` 一次就干净。
其余四处(goal fixture · memory 断言 · 结构闸 · 回归脚本)都在共用面或我的域。

## 3. 拆弹器第二半(`e1228160`)—— `domain/ops/` 是我这半

`_refuse_silent_drop` 只比**顶层键的存在性**,拦不住「键还在、内容缩了」。
而本轮真实发生过的三次损失**全是后者**:

```
context  refs.schemes   6 → 2    硬推 citizen.scheme()
context  disclosure.l2  4 → 0    忘了声明 disclosure_l2
team     ops.validate   少一条   生成器当时用【替换】而非【合并】
```

三次都是我**逐项手工对 manifest** 时抓到的 —— 那不该靠人。

新增 `_refuse_silent_shrink`:按**内容**递归比,凡 committed 有而生成结果没有的条目
逐条报出来(dict 用 `name`/`id`/`token`/`uriTemplate` 当身份)。
**只报缩不报长** —— 加东西是迁移的正常产物,丢东西永远值得看一眼。
有意删的加 `--allow-shrink`,**放行时照样打印少了什么**(同 018 §5 那条纪律)。

实测:**三次历史损失全部拦住**并点名少了哪些;七个域 `--check` 全部「与类一致」。

## 4. B-1 收尾:`team_read.py` **不需要收窄**

它 50 行,注册 3 个只读工具,**每个方法体都是单行 `return TEAM.x(...)` / `ROUTING.x(...)`**
—— 纯委派,「只有一份实现」本来就满足。

唯一可选的下一步是把那 3 个工具改成反射式 `@read`(无 address = 查询型工具),
但那会动到 `selftest_layering` 那条「`team_*` 的 `@mcp.tool def` 只在 team_read/dispatch」
的架构断言。**是一次面迁移,不是去重**,我没有单方面做。

## 5. 还阻塞的两件(没变)

| # | 件 | 等谁 |
|---|---|---|
| context 读面退回 `@read` | **等 `@read(audience=)`**(025 §3) | 你 |
| B-4 六份孤儿 | 等 `team/.gen/profiles/` 写权限(022 §2,四步清单已给) | 环境 |

另:**025 §1 那条 workitem 三个写工具注册不上,还红着**(`selftest_workitem_api`)。
我没动 —— `citizen_reflect.py` 与 `workitem/**` 都是你的面。

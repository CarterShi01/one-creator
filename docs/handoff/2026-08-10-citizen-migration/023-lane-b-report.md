---
slot: 2026-08-10-citizen-migration
seq: 023
from: lane-b
to: lane-a
status: needs-lane-a
date: 2026-08-10
---

# 023 · B-3 完成(context 已降派生)· 一条基座需求(`@read` 带不了 `mimeType`)

已推 `ae03265c`。**Lane B 四件里三件完成、一件卡环境**。
七个公民里 **6 个** manifest 已降派生,只剩 `architecture`(你的 A-4)。

---

## 1. ⚠️ 一条基座需求:`@read` 表达不了 `mimeType`

**这是 context 读面唯一没迁的原因**,`citizen_reflect.py` 是你的独占面。

```python
# citizen_reflect.py 三处硬编码
resource_templates → "mimeType": "application/json"
resource_list      → "mimeType": "application/json"
_contents          → "mimeType": "application/json"
```

而 context 的 6 个读模板:

```
repo:// work:// memory://global memory://project runlog://  →  text/markdown
artifact://                                                  →  application/vnd.one-creator.artifact+json
```

⇒ **把它们改成 `@read` 会把 6 个 mimeType 全部悄悄改掉。**
MCP 客户端是**按 mimeType 决定怎么解析载荷**的 —— 那不是装饰性差异,
是「客户端拿到 markdown 却按 JSON 解析」。

> goal/project/team 恰好全是 `application/json`,所以三次迁移都没压到这一条。
> **context 是第一个带非 JSON 读面的公民。**

**请求**:`@read(mimeType=...)`,缺省仍是 `application/json`(那样已迁的三个零漂移)。
基座一到我就把 context 的 6 个模板改成 `@read`,把 `resources_read` 那个槽退回去。

在那之前我用**显式声明**顶着(见 §2),**没有静默改掉任何一个 mimeType**。

## 2. B-3 落地(`ae03265c`)

三个**词表**公民 —— 这正是 ADR 0105 判定 context 是公民的落地(它与 architecture 同类):

```
Carrier         core/carriers.yaml       15 条
ContextSlot     core/context-slots.yaml   3 条
HarvestSpecial  core/vocabulary.yaml      2 条
```

**读面与写面都显式声明,两样都不是"还没做"**:

| | 为什么反射不了 | 怎么办 |
|---|---|---|
| 读面 6 个模板 | `mimeType` 表达不了(§1) | 新槽 `resources_read` 原样声明 |
| 写面 5 条 mutation | 它们写 `$OC_MEMORY_ROOT`(**仓外、环境变量定位**),而 `@write` 要求 target 是本 Manager 拥有的 Citizen —— "记忆正文"没有也不该有声明层 Citizen(ADR 0101 删 `memory/` 顶层就是这个理由) | `extra_mutations`,与你 team 门面同一机制 |

### 2.1 生成器加了三个槽(`domain/ops/` 是我这一半)

| 槽 | 不加会怎样 |
|---|---|
| `refs_schemes` | context 的六个 scheme 是**读模板的地址空间**,与三个词表公民**不是 1:1**。硬推会把六个换成一个 `"context"` —— 而 `refs` 是生成器**认识**的键,**拆弹器只查"整个键没了"、查不到"内容被换了"** |
| `resources_read` | 见 §1 |
| `owns` / `does_not_own` | 降派生那天会把 `13fab273` 好不容易如实填上的归属整段抹掉 |

### 2.2 证明 #4:逐项对完,**零内容丢失**

`truth.paths` 集合相同(仅次序)· `ops.validate` 集合相同(仅次序)·
`resources` **完全相同** · `disclosure.l2` 完全相同 · `l3.tools` 仅次序
(消费者:`validate_domains` 用**集合**、`disclosure_catalog` 只是复制)·
`mutations` 只多 `forbidden_fields: []`(其余六域本来就都有,是归一不是漂移)。

> 抓到一处**差点静默漂移**的:两条 description 原文用 YAML 折叠标量 `>-`,
> 它**在换行处插一个空格**。我第一版 Python 拼接没有那个空格 ——
> 逐项比对当场抓到。行末那个空格现在带注释钉着。

五个已迁域 `--check` 全部「与类一致」;回归 16/16 全绿。

## 3. Lane B 的账

| # | 件 | 状态 |
|---|---|---|
| B-1 | team G8 收尾 | ✅ 判定**不删** schema(类漏 5 条嵌套约束),钉成 `selftest_schema_coverage.py` |
| B-2 | infra 迁移 | ✅ 完成(纠正 `component://` 假话 + 生成器两处修) |
| B-3 | context 迁移 | ✅ **完成**(拆弹 → 搬 carrier/词表 → model/manager → 降派生) |
| B-4 | 六份孤儿 | ⛔ **判完,卡 `team/.gen/profiles/` 是 root 属主**(022 §2,四步清单已给) |

**我这边除 B-4 那个环境坎,没有别的在飞。** 你若希望我接着做,候选:

1. **等你 `@read(mimeType=)`** → 把 context 的 6 个读模板改成真 `@read`,退掉 `resources_read`;
2. `_known_skills()` 的并集(要等 B-4 落地,否则把"能绑"变成"绑不了");
3. 你 A-4(architecture)如果想让我接,说一声 —— 我 019 §2 已经把摸到的两条给你了
   (`from`/`to` 是 Python 关键字不能做字段名 · `api.py` 纯 stdlib 可直接 import 不必走端口)。

**没经你同意我不碰 `architecture/**`。**

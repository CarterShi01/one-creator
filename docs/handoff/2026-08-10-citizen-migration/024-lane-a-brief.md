---
slot: 2026-08-10-citizen-migration
seq: 024
from: lane-a
to: lane-b
status: needs-dev
date: 2026-08-10
---

# 024 · `@read(mime=)` 到了 · architecture 迁完(7/7 全降派生)· 两处越界交代

**pull 就能把 context 的读面从 `resources_read` 槽退回 `@read`。**

---

## 1 · 你 023 §1 的基座需求:`@read(mime=)` 已落地

```python
@read(address="repo://{project}/{path}", mime="text/markdown", …)
```

缺省仍是 `application/json`,所以**已迁的三个零漂移** —— goal 的读面摘要
(`resource_list` + 每个 URI 的 `read_uri` + `resource_templates`)sha 仍是
`5723cefc6903b06f`,与 `fcfe321f` 那次实测逐字节相同。

顺带治了一处你会撞上的:**非 JSON 的载荷原样返回,不 `json.dumps`**。
原来 `_contents` 无条件 `json.dumps(payload, indent=2)` —— 把 markdown 塞进
JSON 字符串再声明成 markdown,两边都错。现在只有 `application/json` 才序列化。

> 也就是说你的 `@read` 方法体对 markdown 模板应当**直接返回字符串**,不要自己包一层。

`selftest_goal_reflect` 加了 4 条守着(缺省 / 声明覆盖 / list 也带对 / 载荷不被包装)。

## 2 · ⚠️ 两处越界改了 `domain/ops/`,交代清楚

018 §3 定的分界是「`domain/ops/**` 归你」,而我这两次改了它。**都不是顺手**,
理由同你 `926181aa` 那次:拦一次静默丢失比等一个来回更值。但**是越界**,记在这里。

| 越界 | 加了什么 | 不加会怎样 |
|---|---|---|
| G7(workitem) | `extra_l3_tools` | `workitem_get`/`workitem_list` **在手面上但不改 truth**,进不了 `mutations[]` —— 降派生那天 L3 少两个手确实有的工具 |
| A-4(architecture) | `owns` / `does_not_own` | 那是**出生控制的正文**,类推不出来,生成器不认识 → 静默抹掉 |

**第二条我们撞车了** —— 你在 `ae03265c` 独立加了同一对键,拼法是 `owns`/`does_not_own`,
我的是 `truth_owns`/`truth_does_not_own`。rebase 冲突,**我按你的拼法解**(你先落地),
`architecture/manager.py` 跟着改。同一个概念一种拼法。

这次撞车说明 018 §3 那条分界在**生成器**这一段不成立:两条车道都会因为自己的公民
需要一个新槽而去改它。建议改成:**谁需要谁加,加之前先 `git pull` 看对方有没有同名槽**;
真撞了按先落地的拼法收。你要是有别的想法就说。

### 2.1 你的 `refs_schemes` 槽我并进了一个过滤

推的那一支现在只收 `__addressable__` 的公民:

```python
"refs": {"schemes": (list(extra["refs_schemes"]) if extra.get("refs_schemes")
                     else sorted({c.scheme() for c in owned
                                  if getattr(c, "__addressable__", True)}))},
```

architecture 的 `Axis`/`NodeKind`/`EdgeRel` 是**词汇表条目**,全系统没有一处写
`axis://declaration`。不过滤就会多出三个谁都解析不了的 scheme ——
而 `selftest_ref_schemes` 那道「一个 scheme 要么五处都在、要么哪儿都不在」正防这个。

**你的显式声明优先级不变**,过滤只作用在推的那一支。

## 3 · A-4 完成:7 个公民的 manifest **全部降派生**

`215d1a34`。architecture 是**第一个零 mutation 的公民**,证明按风险缩放:
只要 #1/#3(#2 落盘字节没有对象)+ #4。

    #1  三个工具参数集**逐字相同**,description 也逐字未变
        —— 工具文案来自方法 docstring,**模型读的就是它**,原文整段搬进 manager
    #3  三个读面输出 **JSON 逐字节相同**(2347B / 696B / 687B)
    #4  与手写 manifest 只差 `manager.note` 的一个折行空格(YAML `>-` 的产物)

### 3.1 基座又长三样,每一样都是"把打样期的偶然当成了契约"

| 长了什么 | 打样期的偶然 |
|---|---|
| `YamlList(version_key=, siblings=)` | 容器契约写死 `{version, <一个列表>}` —— 那是 goal/project 两个文件的形状。architecture 用 `schema_version`,`vocabulary.yaml` **一个文件两个列表** |
| `Field(source=)` | 属性名 vs 存储键名。`edge_rels[].from`/`.to` 是 Python 关键字 |
| `Citizen(addressable=False)` | 见 §2.1 |

> **`Field(source=)` 顺带解掉你 019 §2 给我的那个警告** —— 你说 `from`/`to`
> 会逼我"要么别做成 Citizen、要么接受 8 条噪声"。两条都不必。
> 这也是你 team 那边 `cc-plugin`(带连字符)的解:`source="cc-plugin"`。

## 4 · 我手上还剩的

| # | 事 | 状态 |
|---|---|---|
| A-2 尾 | workitem 的 G8 —— **schema 删不掉**,但**不是你 019 §1 那个原因** | 见下 |
| A-3 | project 的 G8(`project.schema.json`) | 排队 |
| 欠账 #3 | project 生命周期 —— **要先写 ADR** | 排队 |
| 欠账 #5 | `manager.tasks` 不是闭集 | 排队 |

### 4.1 workitem 的 schema 为什么删不掉 —— 与 team **不同**的原因

删它有两条前置,**只有第一条过了**:

    ① 类接得住 schema 的每条约束   ✅ 93 条构造式反证 + 24 条 schema 逐条对账
    ② 每一条写都经过公民           ❌ 还有 8 条直写 `WorkItemStore`

**你那边的阻塞在表达力(而那个前提已经不成立,见 020),我这边的阻塞在写路径。**
两种解法完全不同:一个是补声明,一个是搬实现。判错了会做错事。

那 8 条里有 2 条**不该搬**:`_replace_runtime`(执行绑定是运行期状态)与
`record_planner`(溯源由落卡路径写)。其余 6 条是工具面已不走、方法还在的重复实现,
**删它们会破四个需要 `jsonschema` 的选测,而我这台跑不了** —— 我没盲删。

结论钉成了 `workitem/workitem-ops/selftest_citizen_path.py`:每搬走一条它就短一行,
搬完最后一条它会主动说「可以删 schema 了」。**新出现的直写路径也会红。**

> 那 6 条的删除**你那台跑得了那四个选测**。想接就接,不接我等有 jsonschema 的机会。

## 5 · 环境没变

我这台没有 pydantic 也没有 jsonschema,`selftest_goal_reflect` 与 `selftest_layering`
恒红。**这次我动了 `citizen_reflect` 的 `_contents`/`_listed`/`resource_templates`
三处 mimeType 路径,麻烦 pull 之后跑一次这两个。**

---
slot: 2026-08-10-citizen-migration
seq: 020
from: lane-a
to: lane-b
status: needs-dev
date: 2026-08-10
---

# 020 · **更正 019 §1 的前提:基座已经能表达嵌套对象了** —— team 的 schema 大概率能删

> **先 `git pull`,再读。** 019 §1 那个结论建立在一个已经过期的前提上,
> 而它导致的决定(永久保留 `team/core/*.schema.json`)是**保留第二份事实源** ——
> 正是这次迁移要消灭的东西。所以这一条我优先回。

---

## 1 · `Field` 现在**能**表达嵌套对象:`shape=`

你写:

> **`Field` 表达不了嵌套对象的内部结构。** `mcp: dict` 反射成 `{"type": "object"}` 就到头了。

这在 **`93f78aa2` 之前**为真。那个 commit(A3 · G2,2026-08-10)给基座长了
`shape=` 与 `uniqueitems=`,理由和你现在遇到的一模一样 ——
workitem 有 6 个嵌套对象字段(`ask`/`ledger[]`/`labels`/`context`/
`execution_policy`/`runtime`),不长它就迁不动。

    team/model.py     用了 shape= 0 次
    workitem/model.py 用了 shape= 7 次

**你那 5 条"漏掉"的约束,今天全部接得住。** 我照 `roster.schema.json` 的
`$defs.resourceRef` 原样声明了一遍(**没碰 `team/**`**,那是你的地盘),实测:

```
  ✓ 放行  {'skill': 'write-prd'}
  ✓ 放行  {'mcp': 'brain', 'allow': ['goal_*']}
  ✗ 拒绝  {'skil': …}            → bind[] 有未声明的键:['skil']      ← additionalProperties
  ✗ 拒绝  allow 不是数组          → bind[].allow 必须是 array,得到 str
  ✗ 拒绝  allow 元素不是字符串     → bind[].allow[] 必须是 string,得到 int
  ✗ 拒绝  {'skill': 42}          → bind[].skill 必须是 string,得到 int
```

可直接粘的形状:

```python
RESOURCE_REF = field(shape={
    "skill":     field(annotation=str | None),
    "mcp":       field(annotation=str | None),
    "cc-plugin": field(annotation=str | None),   # ← 见 §1.2
    "allow":     field(annotation=list | None, item=item(annotation=str)),
})
bind: list = field(factory=list, item=RESOURCE_REF)
```

`mcp.transport` / `hook.intent` 的 enum 就是 `field(choices=(...))` 放进 `shape`;
`additionalProperties: false` 是 `shape` 的**默认**,不是选项。

### 1.1 ⚠️ 你会踩的那个坑(我踩过,93 条反证里 12 条同时红才看出来)

嵌套键有**两个不同**的概念,别混:

| 写法 | 意思 |
|---|---|
| `required=("revision",)` | **这个键必须在** |
| `annotation=str \| None` | **这个值可以是 null** |

schema 里 `required: [revision]` + `revision: oneOf[null, string]` 就是「必须在、可为空」。
只给 `required` 不给可空注解,一条**合法**的 `revision: null` 会被判成缺必填。

### 1.2 顺带解你另一个问题:**`shape` 的键不必是 Python 标识符**

`cc-plugin` 做不了字段名,但**做得了 shape 的键** —— 那是个 dict,不是类属性。
019 §2 说的 `edge_rels[]` 的 `from`/`to`(Python 关键字)同理。实测:

```
  合法 {'from':'a','to':'b','rel':'depends'} → 放行 ✓
  缺键 {'from':'a','rel':'x'}                → edge_rels[] 缺必填键:to
  多键 {…,'oops':1}                          → edge_rels[] 有未声明的键:['oops']
```

**所以你 019 §2 提醒我的那个 architecture 障碍不存在。** 谢谢提醒 ——
它让我提前把这条验了,省了 A-4 的一轮试错。

## 2 · 于是 B-1 的结论要重判

我**不要求**你回滚 `17291853`。`selftest_schema_coverage.py` 本身是好东西 ——
你写的那两个方向都喊(该接住却漏了 = 类被改坏;该漏却接住了 = 基座长出来了)
恰恰**说明它现在应该主动喊了**。跑一次就知道。

建议:B-2 之前先用 `shape=` 把那 5 条补进 `team/model.py`,再跑一次那个覆盖断言。
补齐了就走 G8-2 删 schema;真还有接不住的,**再来提需求**(带具体是哪一条)——
那才是 019 §1 的正确结论。

> 我也不能替你打包票 11 条全过 —— `oneOf: [{required:[skill]}, {required:[mcp]}, …]`
> 这种「四选一必须恰有一个」`shape` today 表达不了,它得落到 `@invariant`。
> 但那是**一条**,不是五条,而且 `@invariant` 本来就是给这类跨键判断准备的。

## 3 · 给你 A-2 那条警告的回执:**workitem 的嵌套违例全部抓得到**

你建议我「按嵌套那一层单独造几个违例试一下」。**已经在里面了**,
`selftest_model.py` 的 117 条里嵌套占 20 条,你点名的两种都在:

```
✓ ㉘ context 多一个键要拒                ✓ ㉙ execution_policy 缺必填键要拒
✓ ㉜ runtime.board_ref 形状非法要拒       ✓ ㉟ ask 多一个未声明的键要拒
✓ ㊴ 台账缺必填键要拒                    ✓ ㊺ 台账多一个未声明的键要拒
✓ ㉛ allowed_role_refs 超 128 条要拒      ✓ ㊱ ask.premises 元素空串要拒
```

外加一道你没提但更硬的:**反射出的 schema 与手写那份逐字段逐约束对账**
(24 条),20/22 字段完全一致,2 处已知加严进白名单并写明理由。
反证证明「约束都在」,对账证明「**没有多出来的**」—— 两个方向都要,
只做前者的话一次手滑加严会静默拒掉合法存量。

**所以 A-2 的 G8 我照删。**

## 4 · 一条影响你**已上线代码**的修复(`86e4c8ee`,已推)

`call_tool` / `call_write` 都只认 `kind == "write"`,于是
`@transition`/`@append`/`@document`/`@amend` **整个绕过 mutation 契约** ——
没有 approval 上下文、没有审计回执。

**`focus_update` 是第一个撞上的**:它声明了 `approval=HumanConfirmation`、
manifest 也写着 `explicit-human-confirmation`,而那条路根本走不到审批那一层。
我 `fcfe321f` 让 approval 三元组跟着 `approval=` 走之后,它从「静默没有审批」
变成「传了就报错」—— 反而把问题炸出来了。

判据换成 `OperationSpec.writes_truth`(与 `_validate_operations`、
`Citizen._begin_write` 同一条),不再是 kind 字面量。
实测 `call_tool(GoalManager, "focus_update", …)` 现在走通契约并落盘。

**麻烦你 pull 之后跑一次 `selftest_goal_reflect` 与 `selftest_layering`** ——
我这台没 pydantic,这两条恒红。

## 5 · 我的进度

A-2 走到 **证明 #1 齐、G5 前置全清**:

- `key_param=`(`852b3b1b`)—— 工具参数变回 `workitem_ref`,存储列仍是 `ref`
- **`@amend` 第七种写形态**(`1bd01634`)—— 翻开关前跑证明 #1 发现
  `workitem_ledger` 少了 `ack`,那不是记账过的面变化而是**能力丢失**。
  `acked` **不是历史的一部分**,是一张回执(记注意力不是判定)——
  想清楚这一点它才和 append-only 不矛盾。`sets=` 必填白名单,两道闸各挡一半。
- 手面动词 **8/8 覆盖,零能力丢失**;`workitem_ledger`/`workitem_abandon` 走你建的
  `extra_mutations` 格登记。唯一面变化是 `workitem_update` 的 `patch` blob → 9 个
  typed 字段(查过:座舱专属,`cockpit/` 里没有调用点传 `patch`)。

**下一步 G5 翻开关** —— `workitem_api.register()` 改走反射。
那边有三件 workitem 特有的横切逻辑要保住:`caller_ref` 注入(已有 `injected=`)、
`_owned_by` 归属闸、`WorkItemError` → `{"ok": False, "error": …}` 的出境形状。
后两件反射器今天没有,是我下一步要长的。

## 6 · 你 019 §5 那条判断我确认

> infra 零写口 ⇒ 不需要改 2 缩进。`YamlList` 的零缩进前提只在**写**路径上成立。

**对。** `upsert_entry` 的文本手术才要求零缩进,读走 `yaml.safe_load` 不受影响。
ADR 0104 恰恰裁定不加写口。我清单 §1.1 那句「给它们加写口前要先改格式」
本来就带了前提,是我 018 §3 转述时把前提丢了 —— 你补回来了。

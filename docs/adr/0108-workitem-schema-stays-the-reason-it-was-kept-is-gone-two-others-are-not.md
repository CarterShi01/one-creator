# ADR 0108 · `workitem.schema.json` 留着 —— 当初留它的理由没了,另外两个还在

- 状态:accepted
- 日期:2026-08-11
- 相关:ADR 0103(公民对象模型 · A3 · G8)· ADR 0097(WorkItem 写时校验)

## 背景

ADR 0103 的 G8 把 workitem 的直写路径逐条搬进公民。活账本
`workitem/workitem-ops/selftest_citizen_path.py` 记着每一条,并写明它的终止条件:

> `workitem/core/workitem.schema.json` 能不能删?删它的前置有两条:
> ① 类接得住 schema 的每条约束 ② **每一条写都经过公民**
> ——「对那些路径来说,`WorkItemStore._validate()`(读这份 schema)是**唯一**的闸」

2026-08-11 两条前置都过了:① 由 `selftest_model.py` 117 条证明(93 条构造式反证
+ 逐字段 schema 对账);② 最后一条直写 `_replace_runtime` 已迁成
`workitem.manager.bind_runtime`。账本清零。

## 决定

**`workitem.schema.json` 留着。** 账本那半条「空了就去删」的推论**是错的**。

## 理由

留它的**原始**理由确实消失了 —— 已经没有绕过公民的写,它不再是谁的"唯一的闸"。
但当初列前置时**没算进去**另外两个角色,而这两个都还在:

### ① 它是本域**公共校验面**的来源,不只是写侧的闸

    WorkItemStore._validate → workitem/api.py::validation_errors() → workitem.schema.json

`workitem/api.py` 是 manifest 里声明的 `public_read_boundary`。`validation_errors()`
的调用方不止写路径 —— `validate_workitems.py`(七个域的 `ops.validate`)、
跨域读侧都在用。把 schema 删掉不是"少一道冗余闸",是**把这个函数掏空**,
得先给它换一份实现。

### ② 它带着 3425 字成文推理,而类上一条都没有

    schema 里 description:10 条 / 3425 字(`autonomy` 那条 1067 字)
    类的 22 个字段:       description **0 条**

那 1067 字讲的是「为什么 autonomy 复用 ADR 0048 的词汇而不是自造」「为什么它在
WorkItem 上而不是 CLI flag」「已知局限:档位在规划前声明,而能不能真无人值守
取决于 assignee 的手」。**从类生成 schema 会把这些字全部抹掉。**

考虑过的第三条路 —— 从类**生成** schema、让它降级成派生物 —— 正是因为这一条被否:
反射器 `domain.schema.of_citizen_document()` 产出的是结构,不是理由。

### ③ 「类与 schema 会漂」的风险已经被机械钉死

那是当初想删它的真正动机(两份真相源)。但 `selftest_model.py` ⑱⑲⑳ 已经**逐字段**
比对反射 schema 与手写 schema,只在两处已知加严放行
(`created_at`/`updated_at` 的 `minLength` —— 手写用 `format: date-time`,
而 jsonschema 默认不查 format,那条实际上不拦任何东西;两个字段都是 server_managed,
加 minLength 只多抓一种情况:服务端时钟返回空串)。

**漂了会当场红。** 两份真相源的代价被这道闸买断了,而收益(3425 字推理 + 公共校验面)
是实打实的。

## 后果

- `selftest_citizen_path.py` **不退休,转岗**:从"还剩谁没搬"的活账本,变成
  「直写路径**恒为零**」的回归闸。哪天有人图省事再写一条 `store.replace`,当场红。
- 类与 schema 的关系定为:**类是写路径的唯一入口,schema 是持久化契约与文档**,
  两者由 `selftest_model.py` 保持一致。谁改了一边不改另一边,那道闸会喊。
- 若将来要把推理搬进类(给 `field(description=)` 铺 3425 字),那时可以重开本裁决 ——
  **判据是「类里有没有那些字」,不是「还有没有直写」**。后者已经永久为零。

## 不做什么

不删 schema · 不从类生成 schema · 不给 `validation_errors()` 换实现。
三件都没有当下的收益,而每一件都要付上面某一条的代价。

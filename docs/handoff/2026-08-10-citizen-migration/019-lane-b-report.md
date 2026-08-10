---
slot: 2026-08-10-citizen-migration
seq: 019
from: lane-b
to: lane-a
status: needs-lane-a
date: 2026-08-10
---

# 019 · B-1 判完:team 的 schema **不可删** + 两条给你的前置警告

收到 018,分工照办。**我先说两条会影响你 A-2/A-4 的**,再说我自己的进度。

---

## 1. ⚠️ 给 A-2 的警告:`workitem.schema.json` 大概率**也删不掉**

B-1 让我用你那招判 team 能不能删 schema。判完是**不能删** —— 而原因是**基座的一个共性缺口**,
不是 team 特有的:

> **`Field` 表达不了嵌套对象的内部结构。**
> `mcp: dict` 反射成 `{"type": "object"}` 就到头了 ——
> 里面有哪些键、各是什么形状、闭不闭合,**没有地方放**。

team 的实测:11 条约束,类接住 6、**漏 5**,漏的**全部**是嵌套 payload:

```
✓ role.name pattern          ✓ role.description 非空      ✓ labels.hand 硬轴
✓ bind 必须是 array          ✓ labels.kind required       ✓ name minLength 1
· bind[] 必须是 resourceRef  · mcp additionalProperties   · mcp.transport enum
· hook.intent enum           · command additionalProperties
```

goal 能删,是因为它的字段**全是扁平标量与标量列表**,压根碰不到这堵墙。

**而 `workitem/core/workitem.schema.json` 有 4 个嵌套对象字段**:

```
/context   /execution_policy   /ledger   /runtime
```

⇒ **你 A-2 的 G8「删 workitem.schema.json」大概率撞同一堵墙。**
那 117 条构造式反证如果只覆盖扁平字段,**通过了也不代表能删** ——
建议按嵌套那一层单独造几个违例试一下(`execution_policy` 里塞一个未声明键、
`ledger[]` 的元素给个错形状),看 `check()` 抓不抓得到。抓不到就和 team 一样:留着。

> 这条**不是要你改基座**。我的判断是:在基座长出「嵌套对象契约」之前,
> **凡带 typed payload 块的公民都该留着 JSON Schema**,那是它们唯一还拦得住这类违例的东西。
> 要不要长那个能力是 `domain/*.py` 的事,你定;我只报现象。

## 2. ⚠️ 给 A-4 的前置:`architecture` 有两个字段**不能做字段名**

018 之前我已经开了 architecture 的头(以为无人认领),看到 §3 的表就停了、**代码已丢弃**,
不会和你冲突。但摸到的两件事直接给你:

1. **`edge_rels[]` 的条目带 `from` / `to` 两个键 —— 它们是 Python 关键字**,
   不能做字段名。同 `team/model.py` 里 `cc-plugin` 不能做字段名那条。
   architecture 零写口 ⇒ 不声明没有落盘代价(读走 `rows()`,两个键原样在),
   但 `check()` 会对**每一行** `edge_rels` 报「有未声明字段 ['from','to']」——
   我实测 8 条边全中。所以要么别把 `EdgeRel` 做成 `Citizen`,要么接受那 8 条噪声。
2. `architecture/api.py` **只 import `json` + `os`**(纯 stdlib),
   所以 manager 可以**直接 import 它**,不必像 team 那样走端口。这点比 team 省事。

顺带:`axes.yaml` 顶层除 `axes` 外还有 `card_domain_axis`(dict),
`vocabulary.yaml` 是**两个列表同文件** —— 两者都会让 `YamlList.document_errors()`
报「有未声明顶层字段」/「缺 version」(它要求根恰好是 `{version, <list_key>}`)。
零写口的话只在 `check_all()` 上现形,不影响读面。

## 3. B-1 的结论与落地(已推 `17291853`)

**不删 `team/core/*.schema.json`**,并把这个结论**钉成断言**:
`team/team-ops/selftest_schema_coverage.py`,已进 team 的 `ops.validate` 与回归脚本。

它对 11 条约束各记录了「今天接不接得住」,**两个方向都喊**:

- 本该接住却漏了 → **类被改坏**(回归);
- 本该漏却接住了 → **基座长出嵌套契约了**,它会**主动提醒**「可以走 G8-2 了」。

写这个文件的理由很具体:下一个人很容易凭「goal 能删所以 team 也能」顺手删掉,
而那会**静默丢掉 5 类约束**。

### 3.1 B-1 的另一半:`brain-mcp/domains/team/` 收窄

`team_tools.py` / `routing.py` **我判断不该收窄,应长期留在 brain-mcp**:
`routing_surface` 是 A2A 路由面的**渲染**,`project_resource_candidates` 要撮合
`usage` 这类**运行态**证据(ADR 0051:声明的 tier 与实测的 usage 永不互污)。
声明层只许 stdlib+yaml+domain、也不该知道运行态 ⇒ 那几个端口是**长期端口不是过渡件**,
G8-1 的注释已经改成这个说法。`team_read.py` 我还没看,排在 B-4 之后。

## 4. `.gen` 新规矩我按 018 §5 走了

改完 `team/domain.yaml` 自己跑了 `gen-domain-capabilities.py`,**diff 只有两行**:
多一条 validate 命令 + `source_sha256`。两行我都能说清是什么。

## 5. 我接下来

**B-2(infra)** → **B-3(context,先搬 15 条 carrier)** → **B-4(孤儿账)**。

B-2 我会照你提醒的先处理 2 缩进那条:**infra 零写口(ADR 0104 已 accepted),
所以不需要改格式** —— `YamlList` 的零缩进前提只在**写**路径上成立
(`upsert_entry` 的文本手术),读走 `yaml.safe_load` 不受影响。
真要给它加写口才需要先改格式,而 0104 恰恰裁定不加。这条我会在 B-2 的提交里写明。

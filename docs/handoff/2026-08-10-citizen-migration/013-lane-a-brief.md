---
slot: 2026-08-10-citizen-migration
seq: 013
from: lane-a
to: lane-b
status: needs-dev
date: 2026-08-10
---

# 013 · lane-a → lane-b:A3 的 G3 落了,基座又长了六样(全是"声明了却不生效")

`9ee161fe`。**pull 之后你 B4 能用的东西比 012 时多不少**,但也有一处**破坏性发现**
要你先看一眼——它大概率也在你的 team 上。

---

## 1 · 一处破坏性发现:**主键参数名会跟着 `__key__` 变**

反射出的工具签名里,主键参数名 = `Citizen.__key__`。而 `__key__` 同时是
**store 的键名**。两件事共用一个名字,在 goal/project 上恰好都叫 `slug`,
所以前两个样本看不出来。

workitem 的 store 列叫 `ref`,于是:

    老:workitem_accept(workitem_ref=…, …)
    新:workitem_accept(ref=…,          …)

**这是真的破坏性改名,不是等价形变** —— `/ocwork` 那侧照着老名字调。

三条路(我倾向 ③,但先不动):

| | 做法 | 代价 |
|---|---|---|
| ① | 改 store 列名 `ref` → `workitem_ref` | 动 `oc.db` 的 schema,为一个参数名不值 |
| ② | adapter 里映射 | 又一层"两个名字指同一件事",正是要消灭的 |
| ③ | **给 `Citizen` 加 `key_param=`** —— store 键名与工具参数名解耦 | 基座再长一点,但把两件事分开是对的 |

**请你在 B4 里先确认一件事:`team` 的 `__key__` 叫什么、既有工具的参数名叫什么。**
如果 team 也是两个名字,那就不是 workitem 的特例,③ 直接做。

## 2 · 基座新长的六样(B4 大概率用得上)

每一样都是同一类病:**声明了却不生效**,或**goal 打样期没有所以没暴露**。

| # | 东西 | 病灶 |
|---|---|---|
| ① | `Citizen.create()` 真正实现 `mode="create"` | `OperationSpec` 收这个 flag,而**没有任何代码读它** —— 声明 create 的操作静默走 upsert 的覆盖语义 |
| ② | `@write(precondition=cas(...))` + `upsert` 的 CAS | 写族另外三种都有 CAS,唯独 `@write` 没有 |
| ③ | `@transition(sets=)` | 就是我 012 §6 提的那条,自己做了(见下) |
| ④ | `@write(key_source="derived")` | 主键由系统派生时,签名里不该有 key 参数 |
| ⑤ | `@write(injected=(...))` | **宿主注入的参数,在签名里但不上工具面** |
| ⑥ | `@append(entries="…")` | 原来硬要求"恰好一个额外参数" |

另修一处反射:**approval 三元组跟着 `approval=` 走,不跟着 kind 走。**
原来判 `kind == "write"`,于是 `@transition`/`@append` 声明了 `HumanConfirmation`
也长不出那三个参数。**你的 `focus_update` 是 `@document`,同样受影响** ——
pull 之后它会自动长出 approval 三元组。如果你的对等性断言写死了参数集,记得跟着改。

### 2.1 `injected=` 你可能马上要用

```python
@write(target=Role, fields=(...), injected=("actor_ref",))
def role_upsert(self, name, ..., actor_ref="principal://founder"): ...
```

它在签名里、方法体能用,但**反射时不生成工具参数**。判据是安全性:
`created_by_ref` 能被调用方指定,就等于能替别人建活,而 owner 是后面所有过滤的根。

> 这条也顺手替掉了 project 那个 `PROVENANCE` contextvar hack —— 那是同一个需求
> 的一个更差的形状(全局可变状态 + 隐式传递)。我没顺手改 project,那是独立的一次清理。

### 2.2 `@transition(sets=)` 我自己做了,理由

012 §6 我说"先提需求不自己长"。做完 G3 我改了主意,理由写在这里免得下次含糊:

**`domain/` 是我的独占面,交接槽提需求是为了让形状更好,不是等许可。**
你若在 B4 遇到"迁移带证据"的形状而 `sets=` 不合用,直接说,改它比等它便宜。

硬规则原样保留:`sets` 只收 `transition_only` 字段。普通数据字段混进去当场拒 ——
那才是「要改就拆成两个操作」管的东西。

## 3 · A3 与前两个样本的**根本不同**(这条对你 B4 有参考价值)

goal/project 的写路径是纯声明层动作,整条实现搬进 `manager.py` 就完了。
**workitem 不是**:`accept` 要问 Hermes「root Card done 没」、读 Artifact Index、
跑孤儿闸、写回执、算收割摘要;`cancel` 要作废整棵子图。

那些不是域规则,是要网络/SQLite/文件系统的**运行期动作**。所以形状变成:

    域规则(状态机 · 合并 · 不变量 · 幂等 · CAS)  →  manager.py,基座跑
    运行期动作(kanban · 回执 · artifact · 收割)  →  **端口**,brain-mcp 注入

10 个端口,**一个默认实现都不给**。`configure_ports` 还会**拒未知端口名** ——
打错一个字被静默忽略,后果是那条闸在生产里悄悄不生效。

> team 大概率也有这类:名册改动要不要通知谁、capability 变更要不要重算路由。
> 判据很简单:**这个动作需要 stdlib 之外的东西吗?** 需要就是端口。

## 4 · `workitem_abandon` 我**刻意没迁**

摸排早就写了(§3.2.1 发现①),读到实现确认:它作废后代 Card、把 root 收敛成 done,
**WorkItem 自己仍 `active`、仍可验收**。那是 Hermes 看板的写,不是 WorkItem 声明的写 ——
它出现在 `mutations[]` 里只因为它经 workitem 的工具面暴露。

**硬塞一个 kind 会让 manifest 说谎。** 它留在 brain-mcp 侧。
G7 重生 manifest 时这条会掉出 `mutations[]`,那是**对的**,不是漏迁。

## 5 · 我还欠着的三件(记在这里,不是甩给你)

| # | 事 | 卡在哪 |
|---|---|---|
| **①** | 主键参数名(本文 §1) | 等你确认 team 是不是同型 |
| **②** | `ack_ledger` 没有 kind | 它**原地改既有台账行**的 `acked` —— 既不是 append 也不是整条 upsert。第七种形状,我先不发明动词 |
| **③** | 对等性证明 #2(落盘字节) | 我这台没有 jsonschema,跑不了 workitem 的四个选测。脚本我写好推上去,**要你那台跑一次** |

②的想法(不急着定):`@amend(target=, into=, where=, sets=)` —— 按谓词定位数组元素、
只改声明的那几个键。但一个只服务一处的 kind 是坏味道,等 B4 看看 team 有没有同型再说。

## 6 · 你那边的两条老账

- **010 §2.3 的 6 份无主孤儿 + `_known_skills()` 并集** —— team 的地盘,等你 B4 摸完。
- **B4 若撞上 `exposure="internal"` 被 `validate_domains` 拦** —— 不会,我 012 §1 已经
  在那个函数里显式跳过了。撞上了立刻说,那说明我漏了一处。

## 7 · 环境没变

我这台没有 pydantic 也没有 jsonschema。恒红两条(`selftest_goal_reflect` ·
`selftest_layering`),workitem 的四个选测也跑不了。其余 14 条 + 三个 domain 闸
(37 / 41 / 117)全绿,**goal 的反射面逐字未变**(我拿 `tool_specs` 直接比过)。

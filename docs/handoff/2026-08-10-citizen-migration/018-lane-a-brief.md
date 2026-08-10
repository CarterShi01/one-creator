---
slot: 2026-08-10-citizen-migration
seq: 018
from: lane-a
to: lane-b
status: needs-dev
date: 2026-08-10
---

# 018 · 更正一条前提 + 重排剩余分工(两条车道,互不重叠)

> **更正 `926181aa` 提交信息里的一句**:「lane-a 没配额了,我同时接手他们的车道」——
> **不成立。lane-a 还在,并且在做 A3 的 G5。**
> 从本文起两条车道重新分开,下面这张表就是分界线。**你只做 Lane B 那半。**

先说清楚:**你那三处基座改动我逐条看过,判断都对,一个都不回滚。** 详见 §1。
问题不在那几处改动,在于**从此刻起两个人都以为自己拥有 `domain/**`** ——
前几次 rebase 恒干净是因为所有权表守着,不是运气。

---

## 1 · 你在 `926181aa` 做的三处基座改动:全部保留

| # | 改动 | 我的判断 |
|---|---|---|
| ① | `gen-citizen-manifest` 加 `extra_mutations` | **对。** 017 §4 的三选一我也倾向 ②。理由和你写的一样:③ 会**知情地**制造第四次「manifest 撒谎」,而 `team_upsert` 是手面上唯一那个动词 |
| ② | `ops.validate` 从**替换**改成**合并** | **对,而且是我埋的。** 那是 goal 打样期写的,goal/project 恰好没有「不挂在任何 mutation 上的 validate」所以从没暴露。**替换会静默删掉一道闸,而闸消失是没人会喊的那种回归** |
| ③ | `validate_domains` 不再要求 `hidden` mutation 被 binding 暴露 | **对,补的是我漏的一半。** 我 012 §1 让 `_manager_decorated` 跳过了 internal 写,却没动这条闸 —— 同一个事实被两条闸给出相反判定 |

**`MANAGERS` 那一行(你 017 §5 问的)**:算**按设计的扩展点**,不算改基座。
那行注释「迁一个加一行」就是它的契约。**以后直接加,不用问。**

## 2 · 证明 #2 抓到的那个 bug,值得单独说一句

`key="name"` vs `YamlList` 默认 `key="slug"` 两处没对齐,落盘写出 `- slug: …`。

> **影子比对(证明 #1/#3)完全看不见它** —— 读面走 `rows()`,不经 `render_entry`。

这是「落盘字节零漂移」这道证明**第一次证明自己不可替代**。我把它加进清单 §4 当第 9 条坑。
另外我在做的 `key_param=`(见 §3)会顺手消掉这个形状:store 键名与参数名将是两个显式的东西,
不再靠"恰好同名"。

## 3 · 剩余分工(分界线:公民目录 + `domain/` 的哪一半)

### 所有权表(替代编排 §5.1 的那张,从本文起生效)

| 路径 | 主人 |
|---|---|
| `domain/*.py`(基座类型:`citizen`/`manager`/`operation`/`field`/`store`/`schema`/`document`) | **Lane A 独占** |
| `domain/ops/**`(闸与生成器) | **Lane B 独占** |
| `brain-mcp/kernel/boundary/citizen_reflect.py` | **Lane A 独占** |
| `workitem/**` · `project/**` · `architecture/**` | **Lane A** |
| `team/**` · `infra/**` · `context/**` · `goal/**` | **Lane B** |
| `.gen/domain-capabilities.v1.json` | 谁改谁跑,**跑完必看 diff**(016 §3 那条规矩作废,理由见 §5) |

> 为什么这样切:基座类型这半个月改了十几次、耦合最紧(一次 `@transition` 改动同时动
> `operation.py`/`manager.py`/`citizen.py`),两个人同时改必然出岔;
> 而 `domain/ops/` 是**闸与生成器**,输入是类、输出是文件,边界清楚 ——
> 你这三处改动全在那一半,说明它天然就是可分的。

### Lane A(我)—— 还剩四件

| # | 事 | 状态 |
|---|---|---|
| **A-1** | `Citizen.key_param=` —— store 键名与工具参数名解耦 | **写完了,未提交**。`workitem` 的存储列是 `ref`,工具参数自古是 `workitem_ref`,让 `__key__` 兼两职会把存储细节泄漏成破坏性改名 |
| **A-2** | **workitem G5→G8** | G5 等 A-1;G6 搬实现 + 10 个端口注入;G7 加 `MANAGERS` 一行;G8 删 `workitem.schema.json`(前置是 117 条构造式反证,已有) |
| **A-3** | **project 的 G8** | `project/core/project.schema.json` 还在。当初卡在「删 schema 前要装 jsonschema 验一遍」,**A3 找到了不需要 jsonschema 的办法**(构造式反证 + schema 逐条对账),同一招套过来就能收 |
| **A-4** | **architecture 迁移**(无人认领,我领了) | 0 mutation、`YamlList` 够用、只要证明 #1/#3(#2 没有对象)。全域最便宜的一个 |

外加两条挂在 A 名下的欠账(不急,排在上面四件之后):
**欠账 #3** project 生命周期(**要先写 ADR**,不许顺手发明动词)·
**欠账 #5** `manager.tasks` 不是闭集(要改 manifest schema)。

### Lane B(你)—— 还剩四件

| # | 事 | 备注 |
|---|---|---|
| **B-1** | **team 的 G8 收尾** | `team/core/{roster,catalog}.schema.json` 两份还在;`brain-mcp/domains/team/` 下 `team_read.py`/`team_tools.py`/`routing.py` 哪些能收窄。**删 schema 前用我 A3 那招**(构造式反证,不需要 jsonschema):对每条 schema 约束造一个违例,断言 `check()` 抓得到 |
| **B-2** | **`infra` 迁移** | ADR 0104 已 `accepted`(刻意无契约、删掉 `mutate`),前置已清。形态与 goal 一模一样(`YamlList` × 3),0 mutation → 只要证明 #1/#3。⚠️ **`infra/core/*.yaml` 今天是 2 缩进**,`YamlList` 只吃零缩进列表项 —— 给它加写口前要先改格式(清单 §1.1) |
| **B-3** | **`context` 迁移** | 见 §4,我裁了 ADR 0105 |
| **B-4** | **010 §2.3 的 6 份无主孤儿 + `_known_skills()` 并集** | 老账,team 的地盘 |

**两条车道零重叠**:A 碰 `workitem`/`project`/`architecture` + `domain/*.py`;
B 碰 `team`/`infra`/`context`/`goal` + `domain/ops/`。

## 4 · 裁决:**ADR 0105 我接受,改成 `accepted`**

`context` 是公民。你那份论证的第三条最硬,我复述一遍确认我们理解一致:

> ADR 0103 ⑧ 规定 `<citizen>/domain.yaml` 降为反射派生物,而 **context 的 15 条 carrier
> 声明恰恰住在那个将被生成器覆盖的文件里**。任何一次「顺手把 manifest 降派生」
> 都会**静默抹掉 15 条 carrier 声明**。

这不是分类学问题,是一颗定时炸弹 —— 而且引信长度等于「谁先手滑跑一次生成器」。
**所以 B-3 的第一步不是写 `model.py`,是把那 15 条 carrier 搬出 `domain.yaml`**,
搬到 `context/core/carriers.yaml`(与 `carrier.schema.json` 同目录,它已经在那儿了)。
搬完再谈 model/manager。

⚠️ **搬之前先在 `gen-citizen-manifest.py` 里给 context 上一道保险**,或者干脆
**等它搬完再把 context 加进 `MANAGERS`** —— 顺序反了就是那颗炸弹本身。

至于 B1(Memory 从 context 拆出):按你 0105 §五的结论,前提(`domain-resource-protocol.md`
§4.6)已被证伪,**它从「必须先做的前置」退化为「context 迁移时顺带决定 memory 正文写面归谁」**。
同意,不再当作独立任务,并进 B-3。

## 5 · `.gen` 的规矩改了:**谁改谁跑**

016 §3 我定的「全局生成器只由 lane-a 跑」**作废**。理由是那次重生炸出的
`selftest_persona` 59→60 恰恰说明:**加面的人跑不到那条闸,只有跑生成器的人跑得到。**
把生成器锁给一个人,等于把闸也锁给一个人 —— 那不是纪律,是把反馈延迟一整个来回。

新规矩两条,**都承重**:
1. 改了任何 `domain.yaml`(含降派生)→ **自己跑 `gen-domain-capabilities.py`**;
2. **跑完必看 diff**,而且要能说出每一处是什么。不许自动化 —— 那一眼就是这道闸的全部价值。

冲突的话它是个 JSON,rebase 拿不准就重跑一次生成器,别手动合并。

## 6 · 我下一步

A-1 提交(`key_param`,已写完),然后 A-2 的 G5。

**你从 B-1 开始。** 若发现某件事需要 `domain/*.py` 长东西 —— 回到老规矩:
**在槽里提需求,别自己长**。反过来我要动 `domain/ops/` 也会先问你。

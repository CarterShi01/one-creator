---
id: "0104"
title: "Infra 的写刻意无 typed mutation:profile 直编 as-code,manifest 显式记账,`manager.tasks` 删掉 `mutate`"
status: accepted
date: 2026-08-10
deciders: [founder]
tags: [infra, declaration, mutation, manifest, citizen-migration, write-model]
decision: "裁定 `infra` **不补** typed mutation(不建 `machine_upsert`/`hand_upsert`/`component_upsert`),把它的写模型正式认定为『`infra-manager` profile 直接编辑 as-code YAML,刻意无 mutation 契约』,并做三件事让声明与现实一致:①【删掉假话】`infra/domain.yaml` 的 `manager.tasks` 去掉 `mutate` —— 全仓七个公民里,`mutate` 与非空 `mutations[]` 在 goal/project/team 三处均配对出现,infra 是**唯一**一个声称 `mutate` 却零契约的,按仓内既成惯例它是离群值,删它比留它更接近真相。②【显式记账】`manager.note` 写明『本域的写 = infra-manager profile 直编 as-code,刻意无 typed mutation;审计边界是 git commit,不是 mutation_contract』,让『无契约』从一处**沉默的缺失**变成一条**被声明的选择**。③【留住闸门】`ops.validate` / `checkup` 与 `infra/api.py` 的 fail-loud 读门不动 —— 无契约指的是**没有 typed 写入口**,不是没有校验。**判据三条**(任一不成立即应重开此裁决):写的语义单元跨多个文件、声明正文承载人读散文、写频率低到审批开销高于收益。"
why: "第一性:typed mutation 的价值是**把一次写收窄成一个可审批、可审计、可回滚的原子语义单元**;当写的真实语义单元根本不是『改某张表的某几个字段』时,给它套契约不增加安全,只增加一层**说了不算**的接口。infra 三条机械证据说明它正是这种情况:①【声明正文承载散文】`components.yaml` 正文 373 行里有 52 行(14%)是条目**内**的人读注释——例如 host-cron-doctor 那十行解释『为什么是每小时而不是更密』;goal 的 `goals.yaml`/`areas.yaml` 同口径为 **0**。而基座 `domain/store.py::upsert_entry` 的写法是**整块替换**(从 `- key: X` 到下一个 `- ` 或顶层键),一次 typed upsert 会**静默删掉**这些注释。声明数据在 goal 那里是纯数据,在 infra 这里是『数据 + 为什么』,后者是重建这台机器时唯一的知识载体,不该被一个写工具当噪声抹掉。②【写从不独立发生】`machines.yaml` 与 `hands.yaml` 自 39246c3a(2026-07-29)建成后**一次未改**;那次提交动了 **58 个文件**。加一台机器的真实语义单元是 compose + Dockerfile + runbook + 声明四件一起变,typed mutation 只能给其中最无趣的一件套上契约,而风险在另外 57 件里——这是**假的安全感**,比没有更坏。③【基座今天根本写不了它】infra 三张表的列表项均为 **2 空格缩进**,而 `upsert_entry` 的硬前提是**零缩进**(`goal/core/*.yaml` 文件头已写死这条);缩进不为零时它的精确匹配永不命中,于是把『既有条目』误判为『新增』,追加一个零缩进块 → **产出不可解析的 YAML**(已构造最小复现)。选『补』就意味着二选一:要么重排创始人手写的三份声明文件的字节(正是打样纪律 §0.1 明令禁止的),要么让基座为**全场价值最低**的写面长新能力——两条都是拿次要需求去推主干设计。第二,审批与审计并非缺席,只是住在别处:goal 需要 typed mutation 是因为它的前门是 `/ocgoal`——agent 在对话中代创始人落声明,创始人**看不到 diff**,契约是那道唯一的岗;infra 的写发生在一次显式工程会话里,产物是**带 author 和 diff 的 git commit**,再经 `ops.validate` 与 CI 把关。给它再套一层 mutation_contract 是在已有审计上叠一层更弱的审计。第三,为什么不是『两边都留着,反正不碰』:因为 manifest 从 ADR 0103 起是**派生真相源**,一条与实现不符的字段会被生成器原样搬进 `.gen` 名录,再流进 disclosure/persona——goal 迁移当天就抓到过同型的『manifest 在撒谎』(手写 `validate_after` 只登记一道闸、实际跑两道)。留着 `mutate` 就是留一条等着被下游当真的假话。"
design_refs: ["domain-resource-protocol", "citizen-object-model"]
project: "one-creator"
supersedes: null
superseded_by: null
depends_on: ["0103", "0101"]
related_to: ["0068", "0075", "0099"]
---

# 0104. Infra 的写刻意无契约 —— profile 直编 as-code,manifest 显式记账

> **一句话(Y-statement)**:在「`infra/domain.yaml` 的 `manager.tasks` 声称 `mutate`
> 而 `mutations: []`,写靠 `infra-manager` profile 直编 YAML,无契约、无审批、无审计」
> 这个 context 下,面对「迁移前必须先答:infra 的写要不要变成 typed mutation」这个问题,
> 我们决定**不补 typed mutation,把 profile 直编认定为本域刻意的写模型,并删掉 `mutate`
> 这条假话、在 `manager.note` 里显式记账**,
> 放弃「补 `machine_upsert`/`hand_upsert`/`component_upsert` 以求七个公民写面齐平」这条路,
> 以达成**声明与现实一致 · 条目内散文不被写工具抹掉 · 不为最低价值的写面推动基座**,
> 接受**infra 的写在 MCP 面上永久缺席,审计边界是 git 而不是 `mutation_contract`**。

## 为什么 / 取舍

### 一、这不是「要不要更规范」,是「写的语义单元是什么」

typed mutation 的价值是把一次写收窄成**一个可审批、可审计、可回滚的原子语义单元**。
前提是那个单元真的存在。goal 有:「改一个目标的 why」就是完整一次写,前后无余。

infra 没有。加一台机器的真实语义单元是:

```
docker-compose.yml  +  Dockerfile  +  docs/<x>-runbook.md  +  infra/core/machines.yaml
```

机械证据:`machines.yaml` 与 `hands.yaml` 自 `39246c3a`(2026-07-29)建成后**一次未改**;
那次提交动了 **58 个文件**。`components.yaml` 六次提交,全部是路径重构随手带的。

给这四件里的最后一件套上契约,拿到的是**一条声明改了**的审计,而风险在前三件里。
这比没有审计更坏——它给出一种「这次基础设施变更被审过了」的假象。

### 二、infra 的声明正文里有 14% 是人读散文,typed upsert 会静默抹掉它

同一口径(条目**内**的注释行 / 正文行)机械统计:

| 文件 | 条目内注释 | 正文行 | 占比 |
|---|---|---|---|
| `infra/core/components.yaml` | **52** | 373 | **14%** |
| `goal/core/goals.yaml` | 0 | 33 | 0 |
| `goal/core/areas.yaml` | 0 | 69 | 0 |

被抹掉的是什么,看一眼 `host-cron-doctor` 那条就够了——它条目内有十行注释,解释
「两个节奏别合并」「为什么是每小时而不是更密(doctor 查的全是慢变量,秒级实时零意义;
doctor 是**低频体检**,不是监控)」。**这是重建这台机器时唯一的知识载体。**

而基座 `domain/store.py::upsert_entry` 的写法是**整块替换**:从 `- <key>: X` 扫到下一个
`- ` 或顶层键,中间全部换成 `render_entry()` 的产物。`render_entry` 走
`yaml.safe_dump`,**不可能产出注释**。

> 声明数据在 goal 那里是**纯数据**;在 infra 这里是**数据 + 为什么**。
> 一个只会写数据的工具,不该拿到写这份文件的权。

### 三、基座今天根本写不了 infra 的文件(已构造最小复现)

`upsert_entry` 定位既有条目靠一次**精确、零缩进**的匹配:

```python
if lines[i].rstrip("\n") == f"- {id_key}: {name}":
```

零缩进是硬前提(`goal/core/*.yaml` 的文件头注释已把这条写死)。普查七个公民的声明源:

| 文件 | 列表项缩进 |
|---|---|
| `goal/core/{goals,areas}.yaml` · `team/core/{roster,catalog}.yaml` | 0 ✅ |
| `infra/core/{machines,hands,components}.yaml` | **2 ❌** |
| `architecture/core/{axes,vocabulary}.yaml` | **2 ❌** |

缩进不为零时,精确匹配**永不命中** → `hit is None` → 走「新增」分支 → 在列表末尾追加一个
**零缩进**块。最小复现(对同一条既有条目做一次零语义改动的 upsert):

```
零缩进(goal 式)     : created=False,可解析,items=1        ← 正确
2 缩进(infra 式)    : created=True ,❌ ParserError        ← 静默误判 + 产出坏 YAML
```

真实写路径上 `Citizen.upsert()` 会在写后跑 `revalidate` 并**整文件回滚**,所以后果不是
落盘损坏,而是**每一次 typed infra 写都必然失败**。但那道回滚是**下游**兜的:
`upsert_entry` 自己把「找不到条目」与「条目缩进不是零」**混为一谈**,没有 fail-loud。

于是选「补」只剩两条路,都不体面:

1. 重排创始人手写的三份声明文件的字节 —— 打样纪律 §0.1 明令禁止(动了就没有对等性基准);
2. 让基座为**全场价值最低**的写面长新能力 —— 拿次要需求推主干设计。

> ⚠️ 这条缺陷**不因本裁决消失**:`architecture` 的两张表同样是 2 缩进。它今天
> `mutations: []` 所以碰不到,但基座该 fail-loud 而不是静默误判。已作为需求提给基座车道
> (交接槽 `002-lane-b-report.md`),**不在本 ADR 的落地范围**。

### 四、审批与审计不是缺席,是住在别处

| | `goal` | `infra` |
|---|---|---|
| 写的前门 | `/ocgoal` —— agent 在对话中代创始人落声明 | 一次显式工程会话 |
| 创始人看得到 diff 吗 | **看不到** | **看得到**(git commit) |
| 那道唯一的岗 | `mutation_contract` 契约 + approval | commit review + `ops.validate` + CI |

goal 需要 typed mutation,是因为它的写路径上创始人不在场。infra 的写产物是**带 author
和 diff 的 commit**。再叠一层 `mutation_contract`,是在已有的强审计上盖一层更弱的。

### 五、为什么不是「两边都留着,反正也不碰」

因为从 ADR 0103 起 manifest 是**派生真相源**:一条与实现不符的字段会被生成器原样搬进
`.gen/domain-capabilities.v1.json`,再流进 disclosure / persona / 契约面。

goal 迁移当天就抓到过同型事故:手写 manifest 的 `validate_after` 只登记了一道闸,
实际每次写跑两道 —— **manifest 在撒谎**,G7 降为派生的第一天露馅。

留着 `mutate` 就是留一条**等着被下游当真**的假话。

### 六、`mutate` 是不是「假话」:按仓内既成惯例判,是

`manager.tasks` 在 schema 里是**无 enum 约束的自由 token 数组**(这本身是欠账 #5,归基座车道),
其唯一消费者是 `gen-domain-capabilities.py` / `gen-citizen-manifest.py` 的原样搬运;
`profile_ask` 读的是 `manager.profile_ask.tasks`,**不是** `manager.tasks`。
所以严格说,schema 没规定 `mutate` 必须对应非空 `mutations[]`。

但七个公民的实际用法给出了唯一自洽的读法:

| 公民 | `manager.tasks` 含 `mutate` | `mutations` | |
|---|---|---|---|
| `goal` | ✅ | 2 | 配对 |
| `project` | ✅ | 1 | 配对 |
| `team` | ✅ | 1 | 配对 |
| `architecture` | ❌(只 `propose`) | 0 | 自洽 |
| `context` | ❌ | 5 | 自洽 |
| `workitem` | ❌(另一套词汇) | 6 | 自洽 |
| **`infra`** | **✅** | **0** | **唯一离群值** |

`mutate` 与非空 `mutations[]` 在三处配对出现、零处反例——除了 infra。
**按仓内既成惯例,删它比留它更接近真相。**

## 明确不做

| 不做 | 为什么 / 什么时候做 |
|---|---|
| 建 `machine_upsert` / `hand_upsert` / `component_upsert` | 本 ADR 的裁决本身。三条判据任一翻转再重开(见下) |
| 修 `upsert_entry` 的零缩进前提 | `domain/**` 属基座车道独占,已走交接槽提需求 |
| 给 `manager.tasks` 加 enum 闭集 | 欠账 #5,改的是 manifest schema = 基座 |
| 拆 `infra/` 混合目录(`build/` `compose/` `deploy/` 不属声明层) | 与写模型正交,独立 ticket |
| 动 `ops.validate` / `checkup` / `infra/api.py` | **无契约 ≠ 无校验**,这几道原样保留 |
| 删 `profile_ask` 里的 `infra-manager` 硬编码兜底 | 见「顺带结清」——是**授权闸 fail-open**,已单独提出,不混进本裁决 |

## 落地

1. `infra/domain.yaml`:`manager.tasks` 删 `mutate`;新增 `manager.note` 记账。
2. `python3 domain/ops/gen-citizen-manifest.py infra --check` 不适用(infra 尚未对象化),
   改由 `python3 domain/ops/validate_domains.py` + 全量回归守住。
3. `.gen/domain-capabilities.v1.json` 的 infra 切片随之少一个 task —— 由基座车道跑
   全局 `gen-domain-capabilities.py` 时一并刷新(并发纪律 §5.1:该文件只由 Lane A 跑)。

## 重开此裁决的三条判据

任一**不再成立**,就该回头补 typed mutation:

1. **写的语义单元跨多个文件** —— 若将来 infra 声明能独立于 compose/runbook 单独变更;
2. **声明正文承载人读散文** —— 若 `components.yaml` 的条目内注释被移走(例如迁进 `docs/`),
   声明退化为纯数据;
3. **写频率低到审批开销高于收益** —— 若机器/组件的增删变成常规高频动作。

> 第 2 条最可能先翻。若真要走那条路,**先迁散文再谈契约**,顺序不能倒——
> 反过来做就是让写工具去决定哪些知识该活着。

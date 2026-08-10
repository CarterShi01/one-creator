# 一级公民迁移 —— 全量形状摸排(P0)

> 机制 [`../design/citizen-object-model.md`](../design/citizen-object-model.md) · 决策 [ADR-0103](../adr/0103-citizen-as-object-model-and-manifest-reflection.md)
> 前置样本:`goal` 已迁完(9 commit,四道对等性证明全绿)
>
> **本文不动任何代码。** 它回答三个问题:
> ① 到底有几个一级公民,有没有漏 · ② 每个公民的形状会逼基座长什么 ·
> ③ 历史上欠了哪些操作。三个答案是同一遍阅读的产物。
>
> 摸排日期:2026-08-10。数据全部由机械核查得出,不凭印象。

---

## 0. 判据核查:恰好 7 个公民,没有漏

三条判据(ADR 0101):**as-code 声明源 `core/` + 自己的 manager + 自己的 `*-ops/`**。
对全部顶层目录机械跑一遍:

| 目录 | `core/` | `domain.yaml` | ops | manager | 判据 |
|---|---|---|---|---|---|
| `team` | ✅ | ✅ | `team-ops` | `team-builder` | **3/3 ★** |
| `project` | ✅ | ✅ | `project-ops` | `project-manager` | **3/3 ★** |
| `goal` | ✅ | ✅ | `goal-ops` | `goal-manager` | **3/3 ★**(已迁) |
| `workitem` | ✅ | ✅ | `workitem-ops` | `workitem-manager` | **3/3 ★** |
| `context` | ✅ | ✅ | `ops` | `context-manager` | **3/3 ★** |
| `infra` | ✅ | ✅ | `infra-ops` | `infra-manager` | **3/3 ★** |
| `architecture` | ✅ | ✅ | `architecture-ops` | `system-architect` | **3/3 ★** |
| `domain` | ✅ | — | `ops` | — | 2/3 —— **元规范,刻意不是公民** |
| 其余顶层(`brain-mcp` `cockpit` `external` `tools` `workflows` `founder-ambient` `e2e` `docs`) | — | — | — | — | 0/3 |

### 0.1 `workitem` 是公民

已经是 7 个之一,不是待定项。它的特殊之处不在身份,在**存储与操作形态**(§4)。

### 0.2 `notebook` 不是公民

| 它有什么 | 它没有什么 |
|---|---|
| `brain-mcp/domains/notebook/`(adapter) | ❌ `notebook/core/` |
| `external/notebook`(文件库) | ❌ `notebook/domain.yaml` |
| 三个**项目级**角色(`notebook-gardener` / `-synthesizer` / `-editor`,`labels.project: notebook-manager`) | ❌ 自己的 `*-ops/` |

**它今天是一个 project(`notebook-manager`),不是一个 domain。**
[`domain-resource-protocol.md` §4.8](../design/domain-resource-protocol.md) 把它列为**二选一的未决**:
保持 project-scoped,或升为顶层 domain。**本次不动它** —— 升格是一次独立决策,
不该被迁移顺手带过(那正是 `capability/` 那次的错法)。

### 0.3 brain-mcp 的 13 个域 ≠ 7 个公民(别混)

```
brain-mcp/domains/  agent execution goal identity infra memory notebook
                    project record schedule team usage work        (13)
   ↳ 有对应公民:goal infra project team                             (4)
   ↳ 无公民   :agent execution identity memory notebook record schedule usage work  (9)
   ↳ 公民无 brain 域:architecture context workitem                  (3)
```

这两份清单**本来就不该对齐**(`system-model.md` §③ 已写明)。
`memory` 与 `execution` 曾是顶层,ADR 0101 因「没有 `core/` 也没有 `*-ops/`」删掉 —— 见 §2。

---

## 1. `context`:**不建议本轮迁移**,它现在是两个东西粘在一起

### 1.1 摸排结果:manifest 与设计文档直接矛盾

`context/domain.yaml` 的实际内容:

```yaml
truth:
  paths:
    - context/domain.yaml
    - context/core/*.schema.json
    - $OC_MEMORY_ROOT                      # ← 记忆正文
    - $HERMES_HOME/memories/MEMORY.md      # ← 记忆正文
    - $HERMES_HOME/memories/USER.md        # ← 记忆正文
mutations:                                  # 5 个,【全部】写记忆正文
  - memory_unit_open    kind=create-unit      writes=[$OC_MEMORY_ROOT]
  - memory_doc_write    kind=upsert-document  writes=[$OC_MEMORY_ROOT]
  - learn_deposit       kind=append-note      writes=[$OC_MEMORY_ROOT]
  - memory_write        kind=append-note      writes=[$OC_MEMORY_ROOT]
  - memory_ingest_adr   kind=append-index     writes=[$OC_MEMORY_ROOT]
```

而 [`domain-resource-protocol.md` §4.6](../design/domain-resource-protocol.md) 的终态写的是:

```yaml
truth:
  kind: registry
  paths: [context/core/carrier.schema.json, domain/core/domain-manifest.schema.json]
  owns: [ref-syntax, carrier-lifecycle, harvest-destinations]
  does_not_own:
    - memory bodies          # ← 白纸黑字
```

**`owns` / `does_not_own` 这两个字段在实际 manifest 里根本没写**
(它们昨天才由 `fea830c7` 进 schema)。

### 1.2 ⚠️ 上一节的论证有一半站不住(2026-08-10 由 lane-b 纠正)

我原本写的是「context 吞了 memory,这是第四次同型错误」。**那个读法不成立**,
lane-b 核了两侧的**时间顺序**,证据反过来:

- **ADR 0101 是有意把正文归属交给 context 的**。`context/domain.yaml` 的 `carriers[]` 里
  `global-notes` / `project-memory` / `runlog` 三条,`truth_owner` **如实写着 `context`**
  (我复核过,确实如此)。这不是漂移,是**被声明的选择**。
- 而 §4.6 那段 `does_not_own: memory bodies` 是 `memory/` 还**是顶层域时**写的。
  `f1543fed` 同一个提交既做了迁入、又改了这份设计文档,**却没碰 §4.6**。

> **⇒ 矛盾的两侧里,陈的是设计文档,不是 manifest。**
> 「context 吞了 memory」与「§4.6 是 ADR 0101 漏改的残留」是同一份证据的两种读法,
> 而后者有提交顺序支持。**留着这段是因为它本身就是个教训**:
> 看到「代码违反设计」,先问哪一侧更新 —— 我没问,直接判了代码有罪。

### 1.2b 重开 `memory/` 会是第五次同型错误

原文给的两个前置选项里,第一个(重开 `memory/` 并补齐三条判据)**按构造不可能**:
memory 的正文根在 `$OC_MEMORY_ROOT` / `$HERMES_HOME`,**在仓外、由环境变量定位**,
没有一行 as-code 声明数据可放进 `core/`。建一个空的 `memory/core/` = 半套骨架当顶层
= ADR 0101 刚拆掉的 `capability/` 那个错。

第二个选项(「认定它是 brain-mcp 的运行期域」)**不是待建的未来态,它就是现状** ——
5 个 mutation 的 `implemented_by` 全部指向 `brain-mcp/domains/memory/` 或 `brain-mcp/app/`。

### 1.3 结论(2026-08-10 修订)

**不迁。但理由不是「先拆 Memory」——「先答一个问题」。**

原结论说「迁移会把被违反的设计固化进类」。§1.2 之后那个理由弱了(设计文档才是陈的那侧),
但**不迁的结论不变**,换成更硬的那条 —— 就是本节末尾原本已经写到、却没走到底的那句:

**它与其他公民不同的地方**(这是你问的"特性是否一样"的答案):

| | 其他 6 个公民 | `context` |
|---|---|---|
| truth 在哪 | 自己的 `core/` | 一半在自己的 `core/`,一半是**别人的正文**(`$OC_MEMORY_ROOT`) |
| 实例是什么 | Area / Project / Machine…(可枚举的对象) | **没有实例** —— 它是协议(ref 语法 · carrier 生命周期) |
| `core/` 里是什么 | 声明**数据**(yaml) | 只有 `carrier.schema.json` + README,**零数据** |
| 抽象方向 | 数据类 + 操作类 | **它没有数据类可抽** |

第三、四行是关键:**`context/core/` 里没有一行声明数据**。而 ADR 0103 的五段骨架第一段就是
「`core/` = 人手写的声明数据」。**context 连第一段都填不满。**

> **它更像 `domain/`(元规范)而不像公民。** 两者都是「协议 + schema + ops,无实例」。
> 这个观察值得单独一轮:context 该不该和 domain 一样降为**非公民的元规范模块**?
> 那是一次判断,不是一次迁移。

**修订后的前置动作**(lane-a 003 裁定,与本次迁移并行、互不阻塞):

1. **如实填** `owns` / `does_not_own`(`fea830c7` 刚进 schema,context 至今没填),
   并把 `domain-resource-protocol.md` §4.6 改成实况 —— 零风险,
   判据同 B2:**把沉默的矛盾变成被声明的选择**。
2. **答一个问题并落 ADR:context 是公民,还是像 `domain/` 一样的非公民元规范模块?**
   若答「元规范」,它就没有 `@write` 可反射,5 个 mutation 留在它们今天已经在的地方,
   「context 不该拥有正文」这句话连表述的必要都没有了 —— **B1 自动消失**。

---

## 2. `infra`:**技术上最容易迁,但先答一个问题**

### 2.1 摸排结果

```yaml
truth.paths: [infra/core/{machines,hands,components}.yaml]     # 三张表,形状同 goal
mutations: []                                                   # 零
manager.tasks: [review, propose, mutate, validate, materialize, doctor]   # 声称 mutate
manager.profile_ask: {enabled: true, tasks: [manage]}
ops: {validate, checkup, materialize, activate}
```

**`manager.tasks` 里有 `mutate`,但 `mutations: []`。** 这不是笔误 —— infra 的写模型是
**「让 `infra-manager` profile 直接改 as-code 文件」**,不是 typed mutation。

后果很具体:**infra 的写没有契约、没有 approval、没有审计。** 别的公民写一条声明会落一行
`mutation_contract` 审计;改一台机器的声明不会。

### 2.2 与其他公民的异同

| | 结论 |
|---|---|
| 存储形态 | ✅ **和 goal 一模一样** —— 三个 `YamlList`,一个 Manager 管三个 Citizen(goal 是两个)。**零基座改动** |
| 读面 | ✅ `infra/api.py` 已是标准读门 |
| 写面 | ⚠️ 零 typed mutation,写靠 profile 直编 YAML |
| 目录纯度 | ⚠️ **`infra/` 是混合目录**:`core/`(声明)+ `build/` `compose/` `deploy/`(Docker 构建物)。后三个不属于声明层 |

**所以「infra 不适合迁」这个直觉,指向的不是存储形态**(那是全场最简单的),
**而是那个混合目录 + 零契约写面**。

### 2.3 结论

**技术上它是六个里最便宜的一个**(和 `architecture` 并列),但迁之前要答一个问题:

> **infra 的写要不要变成 typed mutation?**
>
> - 要 → 迁移时顺带补 `machine_upsert` / `component_upsert`,写面获得契约+审批+审计
> - 不要 → 那 `manager.tasks` 里的 `mutate` 是**说了假话**,应删掉,并在 manifest 里
>   显式记「本域的写是 profile 直编,刻意无契约」

**这个问题不答,迁移就只是把一份不一致搬了个地方。** 答完再迁,成本很低。

---

## 3. 四个迁移目标的形状

### 3.1 存储形态 → 基座要长什么

| 公民 | `core/` 实际内容 | 需要的 store | 基座现状 |
|---|---|---|---|
| `architecture` | `axes.yaml`(一个列表)· `vocabulary.yaml`(**两个列表同文件**) | `YamlList` ×3 | ✅ **已有** |
| `project` | `<slug>.yaml` **每实例一份** + `labels.yaml` | **`YamlDir`** 🆕 | ❌ 要长 |
| `team` | `roster.yaml` `catalog.yaml` `hands.yaml` `labels.yaml` + `roles/*.md` `skills/*.md` `commands/*.md` | `YamlList` ×4 + **`BodyFile`** 🆕(**不是 `MarkdownDir`**,见 §3.1.1) | ✅ 已长 |
| `workitem` | `$HERMES_HOME/oc.db:workitem` + 三份 schema | **`InjectedStore`** 🆕(**不是 `SqliteStore`**,见 §3.1.2) | ✅ 已长 |

#### 3.1.1 ⚠️ 这一格我猜错了:team 要的是 `BodyFile`,不是 `MarkdownDir`(2026-08-10 修正)

上表原写「`MarkdownDir` —— 第三种 store」。**读完内容才发现它不是 store。**

实测 `roster.yaml` 45 条 role vs `roles/*.md` 39 份:**零孤儿**,md 全是 roster 的子集;
6 条声明没有正文(`goal-manager` `project-manager` `context-manager` `workitem-manager`
`system-architect` `mcp-canary` —— 都是新角色,prompt 还没写)。

> **声明在 `roster.yaml`,md 只是那一条的正文。** 它没有独立身份,
> 所以不该有自己的 `Citizen`,也不该有自己的 store。

判据一句话:**能不能脱离声明行单独存在?** 不能 → **侧车**,不是 store。

基座因此长的是 `BodyFile`(`domain/store.py`):`read/write/keys/orphans/missing`,
带 frontmatter 切分,**缺席合法**(那是"还没写 prompt",不是错误)。

**顺带报出一处欠账**:`skills/*.md` 有 **8 份孤儿** —— 有正文却没在 `catalog.yaml` 登记
(`deploy-beijing-exposed` · `learn-from-*` 六份 · `write-design-doc` · `write-prd`)。
roles 侧零孤儿,skills 侧 8 个。`BodyFile.orphans()` 如实报,不替 team 决定怎么处置。

#### 3.1.2 ⚠️ 这一格也猜错了:workitem 要的是 `InjectedStore`(2026-08-10 修正)

上表原写「`SqliteStore`」。**那个名字承诺错了东西。**

workitem 的 truth 是 `$HERMES_HOME/oc.db` —— **按 principal 分库**(`_home_for_caller`)、
带 WAL、带写时导出、**5 张表共用一个 kernel**(`brain-mcp/kernel/oc_store.py`,
workitem 只是其中一张)。把那套搬进 `domain/` 会让声明层依赖 sqlite + tenancy + 导出机制,
**违反 ADR 0103 ⑥「声明层零新依赖(stdlib + PyYAML)」这条硬约束**。

> 判据:**truth 在不在仓里?**
> 在 → store 自带实现(`YamlList` / `YamlDir` / `BodyFile`);
> **不在 → 只声明契约,实现由 brain-mcp 注入**(`InjectedStore`)。

**好消息:它沿用同一套 store 接口,`Citizen` 一行没改** —— S1 的冻结守住了。
「快照」的语义从**文件文本**变成**那一行**,`read/lock/snapshot/restore/write_entry`
五件套对文件与对数据库是同构的。这说明接口一开始就抽对了。

唯一的接口扩展:`write_entry(key, entry, expected=)` 把 CAS 期望值**传下去**,
由实现在一条 SQL 里比对 —— 只在 `_begin_write` 比一次是 **check-then-act**,
两个并发写会都通过。文件 store 收下但忽略它(它们靠 `lock()` + 整文件回滚)。

### 3.2 操作形态 → `OperationSpec` 够不够用

现在的 `@write` 签名(`domain/manager.py:79`):

```python
def write(*, target, fields, approval=None, revalidate=(), writes=(), status="implemented")
```

**`target` 与 `fields` 都是必填 —— 它是 upsert-shaped**(「改某个公民的某几个字段」)。
拿 workitem 的六个逐条试:

| mutation | kind | 是 field patch 吗 | 判定 |
|---|---|---|---|
| `workitem_create` | `create` | 是(全字段) | ✅ 能表达 |
| `workitem_update` | `cas-update` | 是,但**带 CAS 前置**(乐观锁) | ⚠️ 要 `precondition` |
| `workitem_accept` | `terminal-accept` | **否** —— 状态迁移 + 前置条件 | ❌ 要新 kind |
| `workitem_cancel` | `terminal-cancel` | **否** —— 同上 | ❌ 要新 kind |
| `workitem_abandon` | `converge-plan` | **否** —— 收敛计划 | ❌ 要新 kind |
| `workitem_ledger` | `append-audit` | **否** —— 追加一条,不改字段 | ❌ 要新 kind |

**6 个里 4 个表达不了。** 这就是必须在铺开前处理的返工风险:

> `OperationSpec` 现在只被 upsert 压测过。如果先把它铺到 project/team/architecture,
> 到 workitem 时要改的是**已经有四个公民在用的契约**。

**建议:P1 阶段一次性把 `@transition`(状态机)与 `@append`(追加)两种 kind 补进基座**,
用 workitem 的六个当设计输入 —— 但**不必先迁 workitem**,只要基座能表达它就行。

### 3.2.1 逐条映射结果(A1a,2026-08-10 完成)

把六条读到实现层之后,基座要长的东西**比上表估的多**,而且抓到三件只有摊开才看得见的事:

| mutation | 实际形态 | 基座要长 |
|---|---|---|
| `workitem_create` | 全字段建 + **`request_id` 幂等**(`_same_request`) | `mode="create"` + `idempotency` |
| `workitem_update` | field patch + **CAS on `revision`** | **`precondition`** |
| `workitem_accept` | `status→accepted` + CAS + 带**非字段参数** `artifact_index_ref` + 四道前置 | **`@transition`** |
| `workitem_cancel` | 同上,进终态 | `@transition` |
| `workitem_abandon` | **见发现①** | 见发现① |
| `workitem_ledger` | 往 `ledger` 数组追加 + 按 `LEDGER_IDENTITY` 去重 + **`at` 由服务端时钟填** + CAS | **`@append`** |

**① `workitem_abandon` 根本不写 WorkItem 的字段。**
读 `workitem_service.py:422` 的 docstring 才发现:它作废**后代 Card**、把 **root Card** 收敛成 done,
WorkItem 自己仍 `active`、仍可验收。**那是 Hermes 看板的写,不是 WorkItem 声明的写。**
它出现在 `mutations[]` 里,只是因为它经 workitem 的工具面暴露。

→ 基座要么长一种「**不写自己 truth 的操作**」,要么这条该重新归类。
**这是纸上映射的全部价值** —— 照着 manifest 的 `kind=converge-plan` 猜,会猜成一次状态迁移。

**② `founder_only` 太钝,需要 `transition_only`。**
goal 里 `status` 是「工具完全不能设」;workitem 的 `status` 是「**工具能设,但只能经特定
transition 设**」。同一个字段修饰表达不了这两件事。

**③ 需要 `server_managed` 字段。**
`at`(服务端时钟)· `acked`(恒从 False 起)· `revision`(CAS 计数器)——
**调用方不能给,系统必须填**。goal 一个都没有,所以打样期没暴露出这个缺口。
它与 `founder_only` 语义不同:那个是「人手改」,这个是「系统填,人也不该改」。

### 3.3 其余三个的操作形态

| 公民 | mutations | 形态 | 判定 |
|---|---|---|---|
| `architecture` | **0** | Manager 只有 `@read` | ✅ 零写口公民,基座够用 |
| `project` | 1 `project_upsert` | upsert + `exposure` 是 founder_only 单向门 | ✅ 基座够用(store 要长) |
| `team` | 1 `team_upsert`(`scoped-upsert`) | **一个 mutation 写两个文件、两种 authority**(`roster.yaml` = domain-truth · `catalog.yaml` = capability-catalog) | ⚠️ 要多 store 写 |

---

## 4. 历史欠账

### 4.1 机械探测:manager 声称能做 vs 真有契约

| 公民 | `manager.tasks` | mutations | 缺口 |
|---|---|---|---|
| `architecture` | review propose validate materialize | **0** | ⚠️ 声称 `propose` 但零契约(可能合理:propose = 起草给人改) |
| `infra` | review propose **mutate** validate materialize doctor | **0** | ❌ **声称 `mutate` 却零契约** |
| `project` | review propose mutate validate materialize | 1 | 只有 upsert,**无生命周期**(归档/复活) |
| `team` | review propose mutate validate materialize | 1 | 另有 draft 五件套但**不在 manifest 里** |
| `goal` | review propose mutate validate | 2 | **`focus_update` 从未建** |
| `workitem` | intake accept abandon update audit | 6 | 相对完整 |

### 4.2 文档承诺但从未建

| 欠账 | 出处 |
|---|---|
| **`goal`:`focus_update`** —— 「focus 是 founder-only 的当前注意力声明,写入应比普通 goal/area 更严格,**可单独建 `focus_update` mutation**,而不是混进 `goal_upsert`」 | [`domain-resource-protocol.md` §4.3](../design/domain-resource-protocol.md) |
| **`infra`:`profile_ask` 硬编码白名单应由 manifest 派生** | 同上 §4.4(goal 迁移已部分派生,infra 那格仍在) |
| **`team`:draft 五件套(`team_draft_create/list/get/decide/apply`)不在 manifest 的 `mutations[]` 里** | `persona.py::TEAM_DRAFTS` 有,manifest 无 |

### 4.3 顺带发现:`manager.tasks` 不是闭集

`workitem` 用 `intake/accept/abandon/update/audit`,其余五个用 `review/propose/mutate/validate/materialize`。
**两套词汇,没有 schema 约束。** 迁移时应收成闭集(或明确认定它是自由词汇)。

---

## 5. 结论与三段式计划

### 5.1 本轮做什么

| 公民 | 本轮 | 理由 |
|---|---|---|
| `project` `workitem` `team` `architecture` | ✅ 迁 | 形状清楚,欠账可定位 |
| `infra` | ⏸ **先答一个问题**(§2.3),答完随时可迁,成本最低 | 迁移不该只是搬运一份不一致 |
| `context` | ⏸ **先拆 Memory**(§1.3) | 现在迁 = 把「不拥有正文」这条被违反的设计**固化进类** |
| `notebook` | ⏸ 不动 | 升格是独立决策 |

### 5.2 能不能并行:两步之后可以三路并行

```
P0  本文(已完成)
      ↓
P1  基座一次长齐 + project 走完 8 步当证明        【串行,一个人】
      YamlDir · MarkdownDir · SqliteStore
      @transition · @append · precondition(用 workitem 六条当设计输入)
      多 store 写(用 team 那条 scoped-upsert 当设计输入)
      ↓
P2  workitem ∥ team ∥ architecture               【三路并行】
      只吃基座,不改基座
```

**并行判据(可执行)**:该公民的 `truth.kind` 与全部 `mutations[].kind`,
在基座里是否**已有**对应 store 与 operation kind。全有 → 可并行;缺任一 → 串行。

按此:**今天只有 `architecture` 满足**;P1 之后三个都满足。

### 5.3 补齐的纪律

补齐与迁移**同一遍读、分两个 commit**:

```
feat(X): 迁移到对象模型      面【零变化】,四道对等性证明守着
feat(X): 补齐 <某操作>       面【有意】变化,带出处,单独验收
```

**不许在迁移过程中顺手发明新动词。** 补的操作必须先在设计文档里有出处
(像 `focus_update` 那样),或当场写一条 ADR。否则对等性证明失去基准 ——
它证明的是「面没漂」,而你同时在加面。

---

*维护:P1 落地后回填「基座实际长了什么」;每个公民迁完回填其欠账的处置结果。*
</content>

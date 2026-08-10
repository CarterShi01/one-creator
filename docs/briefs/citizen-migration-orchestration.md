# 一级公民迁移 —— 双 agent 并发编排

> 摸排 [`citizen-migration-shape-survey.md`](citizen-migration-shape-survey.md) · 机制 [`../design/citizen-object-model.md`](../design/citizen-object-model.md) · 决策 [ADR-0103](../adr/0103-citizen-as-object-model-and-manifest-reflection.md)
> 打样样本:`goal` 已迁完([`goal-citizen-object-pilot-spec-and-plan.md`](goal-citizen-object-pilot-spec-and-plan.md))
>
> **本文写给两个互不通信的 code agent。** 它们只经 git 交接,不共享盘、不互相 SSH。
> 读完本文应当能独立开工,**不需要问对方任何问题** —— 需要问,就说明本文没写清楚,
> 那时走 §5 的交接槽,别猜。

---

## 0. 三十秒版

```
七个公民:goal ✅已迁 | project workitem team architecture infra → 迁 | context → 先拆再判

           Lane A(基座车道,独占 domain/)        Lane B(前置车道,永不碰 domain/)
P1         基座一次长齐 + project 当证明          B1 Memory 从 context 拆出
                                                  B2 infra 写模型定性
           ────────────── 同步点 S1:基座冻结 ──────────────
P2         workitem(压测基座)                    team
           ────────────── 同步点 S2:两个都绿 ──────────────
P3         architecture + infra(都便宜,谁闲谁拿) · context(依赖 B1 的 ADR)
```

**唯一的硬串行点:`domain/` 只能有一个主人。** 其余全部按文件所有权切开。

---

## 1. 为什么是这个次序(判据,不是偏好)

**并行判据**(可执行,开工前自检):

> 该公民的 `truth.kind` 与全部 `mutations[].kind`,在基座里**是否已有**对应的 store 与
> operation kind。全有 → 可并行;缺任一 → 必须等基座。

按此判据跑一遍(数据见摸排 §3):

| 公民 | 缺什么 | 结论 |
|---|---|---|
| `architecture` | 无(0 mutation,`YamlList` 够用) | 今天就能并行 |
| `infra` | 无(形态与 goal 一模一样) | 今天就能并行,**但先答 B2 的问题** |
| `project` | `YamlDir` | 等基座 |
| `team` | `MarkdownDir` + 多 store 写 | 等基座 |
| `workitem` | `SqliteStore` + `@transition` + `@append` + `precondition` | 等基座 |

**三个公民同时往三个方向长基座 = 三份互不相见的设计。** 所以基座必须一次长齐、一个人长。

**为什么 project 当基座的证明而不是 workitem**:workitem 压力最大但最慢,拿它当闸会把
所有人堵住;project 便宜,足够验证 store 抽象对不对(它是第二种 store,goal 是第一种)。

---

## 2. 车道分工

### Lane A —— 基座 + 迁移(独占 `domain/`)

| 任务 | 产出 | 完成判据 |
|---|---|---|
| **A1 基座一次长齐** | `YamlDir` · `MarkdownDir` · `SqliteStore` · `@transition` · `@append` · `precondition` · 多 store 写 | 每样带一个最小 smoke 断言;`selftest_domain_kernel` 全绿 |
| **A2 `project` 迁移** | `project/{model,manager}.py` · manifest 降派生 | 走完 8 步 · **四道对等性证明**(见 §4) |
| **S1 冻结基座 + 出 checklist** | `docs/briefs/citizen-migration-checklist.md` | Lane B 读它就能开工 |
| **A3 `workitem` 迁移** | 同上 | 四道证明 + 6 个 mutation 全部可表达 |

**A1 的设计输入必须是四个公民的形状,不是 project 一个。** 摸排 §3.2 已经把 workitem 六条
逐条摊开了 —— **拿它当 `@transition`/`@append` 的设计输入,但不必先迁 workitem**。
只要基座能表达它就行。

> ⚠️ **A1 最容易犯的错**:只按 project 的需要长 store,到 A3 发现 `OperationSpec` 表达不了
> `terminal-accept`,那时已有四个公民在用这个契约。**A1 完成的判据里必须包含
> 「workitem 六条能在纸上映射完」**,哪怕代码还没写。

### Lane B —— 前置拆解 + 欠账(**永不碰 `domain/`**)

| 任务 | 为什么现在做 | 完成判据 |
|---|---|---|
| **B1 Memory 从 `context` 拆出** | context 现在的 5 个 mutation 全写记忆正文,而设计说它 `does_not_own: memory bodies`。**不拆就迁 = 把被违反的设计固化成代码** | 一条 ADR 定 Memory 归宿 + `context/domain.yaml` 的 `truth.paths` 与 `mutations[]` 清干净 + `owns`/`does_not_own` 补上 |
| **B2 `infra` 写模型定性** | `manager.tasks` 有 `mutate` 而 `mutations: []` —— 写靠 profile 直编 YAML,无契约/无审批/无审计 | 二选一并落 ADR:①补 typed mutation ②认定刻意无契约并从 `tasks` 删掉 `mutate` |
| **B3 欠账补齐** | 见 §3 | 每条带出处,单独 commit |
| **B4 `team` 迁移**(S1 之后) | | 四道证明 |

**B1/B2/B3 完全不碰 `domain/`,与 A1 零冲突。** 这是这个编排能并发的全部依据。

---

## 3. 欠账清单(B3,每条必须有出处)

| # | 欠账 | 出处 | 归谁 |
|---|---|---|---|
| 1 | `goal`:**`focus_update` 从未建**。今天 `focus.yaml` 只能手改,而它是 `/ocgoal` 的第一落点 | [`domain-resource-protocol.md` §4.3](../design/domain-resource-protocol.md) | B |
| 2 | `team`:draft 五件套(`team_draft_*`)在 `persona.py::TEAM_DRAFTS` 有,**manifest 里没有** | 代码 vs manifest | B(随 B4) |
| 3 | `project`:只有 `upsert`,**无生命周期**(归档/复活) | 无出处 → **要先写 ADR** | A(随 A2) |
| 4 | `infra`:`profile_ask` 硬编码白名单应由 manifest 派生(goal 已部分派生,infra 那格仍在) | 同上 §4.4 | B(随 B2) |
| 5 | `manager.tasks` **不是闭集**:workitem 用 `intake/accept/abandon/update/audit`,其余五个用 `review/propose/mutate/validate/materialize` | 机械探测 | **A**(要改 manifest schema,属基座) |

> **补齐的铁律:不许在迁移过程中顺手发明新动词。**
> 补的操作必须先在设计文档里有出处(像 #1),或当场写一条 ADR(像 #3)。
> 否则对等性证明失去基准 —— 它证明的是「面没漂」,而你同时在加面。

---

## 4. 每个公民的迁移套路(照 goal 打样,8 步)

完整版见 [`goal-citizen-object-pilot-spec-and-plan.md`](goal-citizen-object-pilot-spec-and-plan.md)。
压缩成可复用的清单:

```
G0  录基线            四道证明的基准,不录就只剩"看起来对"
G1  (基座已有则跳过)
G2+3 model.py + manager.py    ★ 必须合并成一个 commit —— 结构闸③「每个 Citizen 必须
                                有 Manager」决定的,只落 model.py 的中间态必然红
G4  影子比对          反射出的面 vs 基线,【不替换】
G5  翻开关            ⚠️ 行为变化点 #1,单独 commit
G6  搬实现            ⚠️ 行为变化点 #2,单独 commit
G7  manifest 降派生   gen-citizen-manifest.py <域> --check 进回归
G8  删旧路            按「先确认没有消费者」逐样删
```

**四道对等性证明**(合入的硬门槛):

| # | 证明什么 | 通过标准 |
|---|---|---|
| 1 | 工具面零漂移 | 反射出的 tool 名 + inputSchema 键集 == 基线 |
| 2 | **落盘字节零漂移** | 新旧两条路跑同一组用例,声明文件 `diff` 无输出 |
| 3 | 读面零漂移 | 每个 resource URI 的输出 == 基线 |
| 4 | 名录零漂移 | `.gen` 的该域切片 == 基线 |

**按风险缩放**:有 mutation 的四道全要(尤其 #2);**0 mutation 的只要 #1/#3**
(`architecture` 适用,证明 #2 没有对象,硬凑是仪式)。

**迁移与补齐分两个 commit**:

```
feat(X): 迁移到对象模型      面【零变化】,四道证明守着
feat(X): 补齐 <某操作>       面【有意】变化,带出处,单独验收
```

任何时候都要能回答「这次红是迁移引起的还是补齐引起的」。

---

## 5. 并发纪律(冲突全在这张表里)

### 5.1 文件所有权 —— 越界即冲突

> ⚠️ **2026-08-10 起本表已被 [`docs/handoff/2026-08-10-citizen-migration/018-lane-a-brief.md`](../handoff/2026-08-10-citizen-migration/018-lane-a-brief.md) §3 取代。**
> 变化两处:①`domain/` 按 **类型(A) vs 闸与生成器(B)** 切开,不再整块归 A;
> ②`.gen` 改成**谁改谁跑**(理由:加面的人跑不到那条闸,把生成器锁给一个人等于把闸也锁给一个人)。
> 下表保留作为当时的判断记录。

| 路径 | 主人 | 规则 |
|---|---|---|
| `domain/**` | **Lane A 独占** | B 永不碰。要基座长东西 → 走交接槽提需求 |
| `brain-mcp/kernel/boundary/citizen_reflect.py` | **Lane A 独占** | 同上 |
| `<citizen>/**` | **谁迁谁独占** | 见 §2 的认领表 |
| `.gen/domain-capabilities.v1.json` | **唯一真冲突点** | 各人只跑 `gen-citizen-manifest.py <自己的域>`;**全局的 `gen-domain-capabilities.py` 只由 Lane A 跑**,B 发现它过期就在交接槽说一声 |
| `docs/design/citizen-object-model.md` | 追加式 | 各写各的节,不改对方的段 |
| 本文 · 摸排文档 | 追加式回填 | 同上 |

### 5.2 git 纪律

- **两边都直接推 `master`**,不开长命分支 —— 已实证可行(2026-08-10 两条线零重叠并推成功)。
- **推之前先 `git fetch && git log --oneline HEAD..origin/master`**,看对方动了什么。
- **被拒就 `git rebase origin/master`,不强推。** 只要 §5.1 的所有权没越界,rebase 恒干净。
- **每次会话开工前 `git pull` + 看交接槽** —— `ls docs/handoff/2026-08-10-citizen-migration/ | sort | tail -1`。

### 5.3 回归与"这条红是谁的"

全量回归:`bash docs/briefs/_goal-pilot-regression.sh`

⚠️ **本机(Ubuntu)缺 `jsonschema` 与 `pydantic` 且没有 pip**,所以
`selftest_layering` 与 `selftest_goal_reflect` 会红 —— **那是环境不是回归**,
`run-selftests.sh` 的缺依赖横幅会明说。装得上就先装。

**看到红的第一动作不是修,是分清是不是自己的**:

```bash
git stash -q -u && git checkout -q origin/master
<跑那个测试>            # 红 → 不是你的,去交接槽说一声
git checkout -q master && git stash pop -q
```

### 5.4 同步点

| 点 | 条件 | 谁宣布 | 怎么宣布 |
|---|---|---|---|
| **S1 基座冻结** | A1 绿 + A2 四道证明齐 + checklist 落地 | Lane A | 交接槽写一条 brief,B 收到才开 B4 |
| **S2 P2 完成** | workitem 与 team 各自四道证明齐 | 两边各报一条 | 之后 P3 自由认领 |

---

## 6. 交接槽

**槽位**:`docs/handoff/2026-08-10-citizen-migration/`

协议照 [`../handoff/README.md`](../handoff/README.md),**承重的四条一条不改**:
一条消息一个文件 · 序号全局递增两端共用 · **推了就不再改**(要更正写下一条并点明更正哪一条) ·
轮次看最后一条。

> ⚠️ **一处刻意偏离**:角色名用 `lane-a` / `lane-b`,不用 `dev` / `core`。
> 原协议那两个名字描述的是「开发机 → 部署机」的**回合制**流向,而这里是**两个对等 agent 并发**,
> 没有谁在部署。承重的四条协议全部保留,只换了名字。
> 文件名形如 `003-lane-b-brief.md`。

**什么时候必须写交接槽**(其余时候各干各的,别互相打断):

1. 需要对方动它独占的文件(B 要基座长东西)
2. 同步点 S1 / S2
3. 发现对方的红,或自己推了会影响对方的改动
4. 发现本文没写清楚的分歧 —— **别猜,问**

---

## 7. Lane B 现在就能开工的第一件事

**B2 比 B1 便宜得多,先做 B2**(它只需要一次判断 + 改 manifest,不动代码):

> `infra` 的写要不要变成 typed mutation?
>
> - **要** → 补 `machine_upsert` / `hand_upsert` / `component_upsert`,写面获得契约+审批+审计;
>   infra 随即成为 P3 里最便宜的迁移目标
> - **不要** → `manager.tasks` 里的 `mutate` 是**说了假话**,删掉它,并在 manifest 里
>   显式记「本域的写是 profile 直编,刻意无契约」
>
> 两个答案都要落一条 ADR。**不答就迁 = 把一份不一致搬个地方。**

B1 更重(要给 Memory 定归宿,可能要重开 `memory/` 顶层并补齐三条判据,
或明确认定它是 brain-mcp 的运行期域、不进声明层),值得单独一轮讨论后再动手。

---

*维护:每个同步点过后回填实际结果;计划与现实不符时改本文,别让两个 agent 各按各的记忆走。*
</content>

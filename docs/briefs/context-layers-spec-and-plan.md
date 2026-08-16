# 上下文分层 —— 执行计划

> 机制 [`docs/design/2-interfaces/context.md`](../design/context-layers.md) ·
> 决策 [ADR 0100](../adr/0100-context-layers-subject-axis-root-branch-compact-promote.md)
> 上游协议 [`domain-resource-protocol.md`](../design/domain-resource-protocol.md) ·
> 相邻 [`memory-plane.md`](../design/memory-plane.md) · [`storage-plane.md`](../design/storage-plane.md)
>
> **本文写给执行者(可能是能力较弱的 agent)。** 每一步都是可直接粘贴的命令 + 期望输出 +
> 失败怎么办。**不需要你做任何架构判断** —— 判断已全部做完并写进各步的表里。
> **遇到表里没有的情况,停下来报告,不要自己决定。**

---

## 0. 读之前必须知道的六条

### 0.1 ★ M1 的红绿门不过,后面一步都不许开工

```
派生出的 tier  ==  存量 context-registry.yaml 13 条的 tier   (逐条相等)
```

这是本轮**唯一**的承重前置。它成立 = 新模型与旧模型同时为真 = 后续每一步都是**零行为变更**的重排。
它不成立 = 主体/介质的映射表写错了,**此时改的是映射表,不是放宽门**。

同款套路的先例:ADR 0097 用「authority 一个字没变、存储从 YAML 换 SQLite」把风险摁在一处。

### 0.2 过渡期模式:先加不删,四步走(有样板,照抄)

```
第1步  加新声明        ← 新增 carriers[],旧 context-registry.yaml 原样不动
第2步  加派生 + 对账门  ← 派生 tier / 派生 registry,与存量逐条比对
第3步  切消费者        ← 运行侧改从新 API 读
第4步  删旧            ← 存量降为编译产物,加漂移门
```

`brain-mcp/app/context_resources_api.py` 的头注释记录了本仓已经走通过一次同样的迁移。
**不许跳步。** 特别是第 2 步:没有对账门的第 3 步是不可回滚的。

### 0.3 本机能做什么、什么必须去核心机

| | 开发机(本机) | 核心机 |
|---|---|---|
| M0 盘点(存量 13 条) | ✅ | |
| M0 盘点(C0 三槽字节数) | ⚠️ 只能测本机这只手 | ✅ 每只手各测一次 |
| M1 schema + 红绿门 | ✅ | |
| M2 carriers[] | ✅ | |
| M3 C0 槽声明 | ✅ | 成本实测在手侧 |
| M4 compact/promote | ✅ 写代码 | ✅ **存量收割实跑** |
| M5 registry 降级 | ✅ | |
| M6 双轨收口 / runlog | 写代码 ✅ | **数据迁移必须在核心机** |

本机 `hermes-home/` 只有 `kanban/`,`~/.oc/` 只有 `runner*`——**没有存量数据**。凡涉及真实数据的动作一律进 §9 交接。

### 0.4 次序不可换的三处

- **M1 必须在 M2 前** —— 先有对账门,再改声明。
- **M2 必须落进既有 `domain.yaml`,不许另造集中式 carrier 注册表** —— 那是协议 §1.3 刺 #1 的形状(`team/core/resources.yaml` 的老路)。
  > ✅ **前置已就绪(2026-08-08)**:domain-resource-protocol 的 **P1 已落**,`context` / `workitem` /
  > `goal` / `team` / `infra` / `project` 六份 `domain.yaml` 已存在,manifest schema 与闸已建
  > (`context/core/domain-manifest.schema.json` · `context/context-ops/validate_domains.py`)。
  > 本轮不再需要与 P1 抢时序,但**多了两个前置**,见 §4.1。
- **M4 必须在 M5 前** —— 先把 `harvest` 拆干净,再把 registry 降为编译产物;反过来会在编译产物上改语义。

### 0.5 三个已知会绊人的地方

| 坑 | 表现 | 怎么办 |
|---|---|---|
| 加新 ref scheme 今天**没有闸** | 少登记一处 ⇒ `context_read` 一律 `not_found`,且**静默** | 任何新 scheme 必须同时进三处:`context-registry.yaml` 的 `templates` · `brain-mcp/app/context_reader.py` 的 handler 表(`:366`)· `brain-mcp/kernel/boundary/egress.py` 的 `WORKITEM_REF_SCHEMES`(`:495`)。M1 把这条做成闸 |
| 两条 CI 用不同规则书校验同一棵树 | 改了源侧没重跑 install ⇒ `docs/adr/` 下的自装件用旧 validator 执法,**CI 全绿但执法缺席** | 每次动 `context/core/` 或 `context/materialize/` 后跑 `install-context.sh` 并确认 `git diff --exit-code -- docs/adr/` 干净(ADR 0086 ⑨ 已建此门) |
| `basic-memory` 的 `reindex` 很贵 | 核心机实测 7 个文件 **44.7s**,且遍历全部 project | **不许在写路径上同步调**;M4/M6 的批量动作后统一跑一次 |

### 0.6 术语对照(旧文档还在用旧词,别读串)

| 旧词 | 新词 | 关系 |
|---|---|---|
| tier 0 / 卡内 | C0 `hand-session` | 旧:刻意不入表;新:登记但 `federated` |
| tier 1 / 单期 | C1 `workitem` | 一一对应 |
| tier 2 / 长期(系统存续) | C2 `project` + `medium: git-repo` | |
| tier 3 / 长期(跨任务) | C2 `project` + `medium: memory-center`(项目记忆)**或** C3 `principal` | ★ 旧 tier3 挤了两个主体,这里分开 |
| 溢出 | C0 撞 `budget` 向 C1 的 `promote` | 吸收,非推翻 |
| harvest | `compact`(层内)+ `promote`(跨层) | 一拆二 |
| archive / curated | `accrual` × `compact` 的推论 | 词活着,不再是原语 |

---

## 1. 阶段总览

| 阶段 | 内容 | 阻塞谁 | 验收 |
|---|---|---|---|
| **M0** | 盘点:存量 13 条映射 + C0 三槽实测 | M1 | 一张填满的映射表,零 `?` |
| **M1** | carrier schema + 派生 tier + **红绿门** | 全部 | `--tier-parity` 13/13 通过;零行为变更 |
| **M2** | `carriers[]` 落进各 `domain.yaml`(P1 已落,见 §4.1 两个前置) | M3–M5 | 四条结构闸全绿 |
| **M3** | C0 三个槽声明 + 常驻成本可读 | — | `context cost` 能打印字节和 |
| **M4** | `harvest` 拆 `compact` / `promote` + 孤儿闸 | M5 | 关单收割**首次真跑通** |
| **M5** | `context-registry.yaml` 降为编译产物 | — | 漂移门 `git diff --exit-code` 干净 |
| **M6** | 按新模型归因的缺口修复(双轨 / runlog / 人面) | — | 逐条见 §7 |

---

## 2. M0 — 盘点

### 2.1 存量 13 条的 `(subject, medium)` 映射

**这张表是 M1 红绿门的输入,写错了门就会红。** 判据只有两条,不要引入第三条:

```
subject = 这份上下文的生死由谁界定
medium  = 它的真相住在六介质的哪一格(storage-plane.md §3)
```

| entry id | 存量 tier | subject | medium | 派生 tier | 一致? |
|---|---|---|---|---|---|
| `spec` | 1 | `workitem` | memory-center | 1 | ✅ |
| `plan` | 1 | `workitem` | memory-center | 1 | ✅ |
| `report` | 1 | `workitem` | memory-center | 1 | ✅ |
| `artifact` | 1 | `workitem` | memory-center | 1 | ✅ |
| `adr` | 2 | `project` | git-repo | 2 | ✅ |
| `research` | 2 | `project` | git-repo | 2 | ✅ |
| `design` | 2 | `project` | git-repo | 2 | ✅ |
| `product` | 2 | `project` | git-repo | 2 | ✅ |
| `runbook` | 2 | `project` | git-repo | 2 | ✅ |
| `reference` | 2 | `project` | git-repo | 2 | ✅ |
| `semantic` | 2 | `project` | git-repo(编译产物) | 2 | ✅ |
| `runlog` | 3 | `principal` | memory-center | 3 | ✅ |
| `memory` | 3 | `principal` | memory-center | 3 | ✅ |

> ⚠️ **`memory` 这一条是唯一需要注意的**:它今天挂着两个 template(`global-memory` 与 `project-memory`),
> 即**一条 entry 跨两个主体**。M2 拆条目时它要拆成两条(`principal` 的 `MEMORY.md` 根 +
> `project` 的项目记忆枝),但**M1 阶段不拆** —— M1 只验派生数字,两个主体的 medium 都是
> memory-center、派生 tier 都是 3,门照样绿。**拆条目是 M2 的事,不要提前。**

### 2.2 C0 三槽实测(每只手各一次)

```bash
# 槽 2:resident —— 两份全文
wc -c ~/.claude/CLAUDE.md <repo>/CLAUDE.md 2>/dev/null
wc -c "$HERMES_HOME/memories/MEMORY.md" 2>/dev/null

# 槽 1:catalog —— brain-mcp 暴露的工具名 + skill 名录
python3 -c "import json,sys; d=json.load(sys.stdin); print(len(json.dumps(d)))" < <(oc mcp list-tools 2>/dev/null) || echo "无 CLI,手工从会话 payload 数"
ls .claude/skills/*/SKILL.md | wc -l
```

**期望输出**:三个数字。**没有 CLI 就从一次真实会话的 payload 里数,不要跳过这一步** ——
M3 的验收就是"这三个数能被打印出来"。

**失败怎么办**:`HERMES_HOME` 未设 ⇒ 本机没有存量,记 `N/A(本机无数据)`,进 §9 交接给核心机。

---

## 3. M1 — schema + 派生 + 红绿门(承重)

### 3.1 落地件

| 件 | 路径 | 内容 |
|---|---|---|
| carrier schema | `context/core/carrier.schema.json` | `carriers[]` 条目的 frontmatter/字段 schema,字段表见 `context-layers.md` §5 |
| 派生器 | `context/context-ops/derive_tier.py` | `(subject, medium) → tier`,**唯一实现**,别处不许再写第二份 |
| 红绿门 | `context/context-ops/validate_registry.py --tier-parity` | 逐条比对派生值与存量 `tier` |
| scheme 三处闸 | 同上 `--scheme-registration` | 见 §0.5 第一行 |

### 3.2 `derive_tier` 的映射表(**唯一真相,照抄**)

```python
# context/context-ops/derive_tier.py
TIER = {
    ("hand-session", "federated"):     0,
    ("workitem",     "memory-center"): 1,
    ("project",      "git-repo"):      2,
    ("project",      "memory-center"): 3,
    ("principal",    "memory-center"): 3,
    ("principal",    "federated"):     3,   # USER.md —— ADR 0021 红线,OC 不拥有
}
```

**表里没有的组合一律抛错,不要 fallback 到某个默认值。** 静默默认正是本仓反复吃过亏的形状。

### 3.3 验收

```bash
python3 context/context-ops/validate_registry.py --tier-parity --selftest
```

**期望输出**:`✓ tier parity 13/13` + selftest 红绿例全过。

**失败怎么办**:

| 症状 | 原因 | 处置 |
|---|---|---|
| 某条派生 ≠ 存量 | §2.1 映射写错 | **改映射表**,不许改存量 tier,也不许放宽门 |
| `KeyError: (...)` | 出现表外组合 | 停下来报告 —— 这说明有一类上下文不在模型里,是设计问题不是实现问题 |
| selftest 无红例 | 门是假的 | 补一条故意写错 subject 的红例,确认它真的红 |

**零行为变更检查**:M1 结束时 `git diff` 里**不应有** `brain-mcp/` 下的运行侧改动。
只有 `context/` 下的新增文件 + validator。

---

## 4. M2 — `carriers[]` 落进 `domain.yaml`

### 4.1 两个前置(P1 已落之后新增的,不做完 carriers 一写就红)

**P1 已落**:`context` / `workitem` / `goal` / `team` / `infra` / `project` 六份 `domain.yaml` 已存在,
schema 与闸已建。但直接往里加 `carriers[]` 会**立刻 CI 红**,原因有二:

| # | 前置 | 事实 | 动作 |
|---|---|---|---|
| **A** | manifest schema 未开 `carriers` 键 | `context/core/domain-manifest.schema.json` 是 **`additionalProperties: false`**,顶层 required 12 键里没有 `carriers` | 先给 schema 加 `carriers`(可选数组,`$ref` 到 `context/core/carrier.schema.json`),再写条目 |
| **B** | `memory` / `execution` **还没有 manifest** | 六份里没有它们;协议 §1.2 已判它们"终态需要自己的 manifest",只是尚未建 | 先按协议 §1.2 建这两份 `domain.yaml`(只描述现状,不改行为),再挂 carriers |

**次序**:A 与 B 可并行,但**都必须在任何 `carriers[]` 条目落盘之前完成**。

**不要为 carriers 单独造一个集中式文件** —— 那是协议 §1.3 刺 #1 的形状(`team/core/resources.yaml` 的老路)。

### 4.2 落在哪个 domain

| carriers | 落进 | manifest 在? |
|---|---|---|
| `spec` `plan` `acceptance` `report` `artifact-index` | `workitem/domain.yaml` | ✅ |
| `adr` `design` `research` `product` `runbook` `reference` `CLAUDE.md` `oc-* skills` | `context/domain.yaml`(文种规则归 canon `doc-standard`,carrier 声明归这里) | ✅ |
| `semantic` | `context/domain.yaml`,`writer: machine` | ✅ |
| `MEMORY.md` `USER.md` 项目记忆 `runlog` `global-notes` | `memory/domain.yaml` | ❌ **前置 B** |
| C0 三条(payload / transcript / 卡内) | `execution/domain.yaml`,全部 `truth_owner: federated` | ❌ **前置 B** |

> ⚠️ `context/domain.yaml` 今天的 `refs.schemes` 已是 `[repo, work, memory, runlog, artifact, context]`,
> `resources.read[]` 六条模板齐全 —— **carriers 的 `reads_via` 必须逐条追溯到这里**,不要新写第二份模板表
> (协议 §9 不变量 5)。

### 4.3 条目样例(照抄改)

```yaml
# workitem/domain.yaml
carriers:
  - id: spec
    subject: workitem
    role: truth
    truth_owner: workitem
    root: true                       # C1 的根(ADR 0100 ③;ask 是触发点,不占根位)
    budget: 8000
    medium: memory-center
    writer: agent
    accrual: upsert
    compact: in-place
    promote_to: [project, principal]
    trigger: subject_end
    evict: retire
    reads_via: [work-unit]
    schema: work-doc.schema.json
    audience: [user, assistant]
    visibility: project-members
    status: implemented

  - id: report
    subject: workitem
    role: truth
    truth_owner: workitem
    root_ref: spec                   # 枝必须指回根
    medium: memory-center
    writer: agent
    accrual: append
    compact: never                   # append + never ≡ archive
    trigger: subject_end
    evict: archive
    reads_via: [work-unit]
    schema: work-doc.schema.json
    status: implemented
```

```yaml
# execution/domain.yaml —— 联邦层,第一次变成机器可检的
carriers:
  - id: hand-session-transcript
    subject: hand-session
    role: truth
    truth_owner: federated           # harness 拥有,OC 不存
    medium: federated
    writer: agent
    accrual: append
    promote_to: [workitem, principal]
    trigger: subject_end
    reads_via: []                    # 刻意空:OC 读不到
    status: federated
```

### 4.4 四条结构闸

```bash
python3 context/context-ops/validate_registry.py --carriers
```

| 闸 | 断言 |
|---|---|
| 根唯一 | 每个 `subject` 恰好一条 `root: true` |
| 无孤儿枝 | 每条 `root_ref` 指向的 id 存在且 `root: true` |
| truth 对齐 | `truth_owner` == 所在 `domain.yaml` 的 `truth.owner`,或字面 `federated` |
| 上浮方向 | `promote_to` 只许指向寿命更长的 subject(`hand-session < workitem < project < principal`) |

**M1 的 `--tier-parity` 在 M2 之后仍须常绿。** 这是 M2 不引入回归的唯一证据。

### 4.5 M2 才做的一次拆条目

`memory` 这一条拆成两条(见 §2.1 的警告):

| 新条目 | subject | root? |
|---|---|---|
| `global-memory` | `principal` | `root: true`(`MEMORY.md`) |
| `project-memory` | `project` | `root_ref: global-memory` |

拆完重跑 `--tier-parity`:两条派生 tier 都是 3,**存量那一条也是 3,门仍绿**。

---

## 5. M3 — C0 三个槽

### 5.1 声明

```yaml
# execution/domain.yaml
context_slots:                        # C0 = 装配点,只登记槽,不持内容
  - id: slot.catalog
    fills_from: [project, principal]
    filled_by: disclosure-compiler
  - id: slot.resident
    fills_from: [project, principal]  # CLAUDE.md 根 + MEMORY.md 根
    filled_by: hand-materialization
  - id: slot.recall
    fills_from: [principal]
    filled_by: context_read
```

### 5.2 成本可读(**不设 CI 门**,创始人裁决)

```bash
python3 context/context-ops/slot_cost.py
```

**期望输出**:

```
slot.catalog   ~N bytes   (M 个工具名 + K 个 skill description)
slot.resident  ~N bytes   (CLAUDE.md + MEMORY.md)
slot.recall    ~N bytes   (近 20 次 recall 的中位数)
─────────────────────────
OC 常驻成本    ~N bytes
```

### 5.3 一条纪律检查(新增)

```
slot.resident 的内容不得包含 repo 状态(分支 / git status / 最近 commit)
```

**理由**:harness 已经在 payload 的 System Prompt 里投 `gitStatus`。重复投 = 白烧常驻预算,
而且今天没有任何东西在看这件事。**报 warning 即可,不阻塞。**

---

## 6. M4 — `harvest` 拆 `compact` / `promote`

### 6.1 拆法

| 今天 | 拆成 |
|---|---|
| `brain-mcp/usecases/harvest_work.py`(只做 metadata summary,**不搬运**) | `usecases/compact_context.py`(层内精简,幂等)+ `usecases/promote_context.py`(跨层上浮,**须响亮报错**) |

### 6.2 两个动作的失败处置**必须不同**

```
compact 失败  →  根变胖。可见、可回滚 → 记 warning,继续
promote 失败  →  结论静默丢失。不可见 → ★ 必须响亮报错并阻断关单流程
```

**这是拆开的全部意义。** 若两者用同一套错误处理,拆了等于没拆。

### 6.3 孤儿闸(把纪律变成闸)

```
subject 终结时,该 subject 下每一条 carrier 必须命中 promote_to 或 evict
未命中 ⇒ 判孤儿 ⇒ 阻断
```

落在 `workitem_service` 的关单路径上。**这是 `memory-plane.md` §0 那句「收割一次都没跑通过」的直接修法。**

### 6.4 验收(必须用真实存量,故在核心机)

```bash
# 挑一件已 done 但未收割的 WorkItem
python3 -m usecases.promote_context --workitem <ref> --dry-run
```

**期望输出**:一份清单(哪些上浮到 C2 / C3、哪些退役),**不落盘**。
人看过再去掉 `--dry-run`。**关单是汇总不是门**(ADR 0062:判断权在人)——
孤儿闸只拦「没有去向」,不替人判「该不该留」。

---

## 7. M5 / M6

### 7.1 M5 — `context-registry.yaml` 降为编译产物

```
各 domain.yaml 的 carriers[]  ──编译──▶  context/.gen/carrier-catalog.yaml
                                             │
                                             └──▶ context/core/context-registry.yaml(兼容视图)
```

- 编译器:`context/materialize/compile/carriers.py`
- registry 顶部加 generated banner
- 漂移门:`git diff --exit-code -- context/core/context-registry.yaml`(编译后无差异)
- **派生物不进备份**(`storage-plane.md` §1 规则 1)

### 7.2 M6 — 按新模型归因的缺口

| # | 缺口 | 新模型下的归因 | 动作 |
|---|---|---|---|
| 1 | memory 双轨(`memory_tools.py` vs `memory_center.py`) | **同一主体两个 truth**,违反 domain-resource-protocol §2.1 | 收口到 `memory_center`,旧面降为 shim 再删 |
| 2 | `runlog` 写侧从未建 | C3 的 `append` 枝**没有落点** | 建 runlog-export;顺手改掉 CLAUDE.md 里"它在跑"的错述 |
| 3 | memory 有写无看 | C3 的根只编译出 `audience: assistant` 那一份 | 座舱补 memory 读面 |
| 4 | `project.members` 5 个项目 0 个写 | `visibility` 闸的声明源是空的 | 人写声明,非代码活 |
| 5 | 存量数据未迁(storage-convergence M2-exec) | — | §9 交接 |

**#1 的优先级最高** —— 它在旧模型下只是"迁移没做完",在新模型下是**协议违反**。

---

## 8. 全流程验收(一条命令能跑完的部分)

```bash
python3 context/context-ops/validate_registry.py --tier-parity --carriers --scheme-registration --selftest \
  && python3 context/context-ops/validate-adr.py \
  && bash context/materialize/install/install-context.sh \
  && git diff --exit-code -- docs/adr/
```

四段全绿才算一轮干净。第四段是 §0.5 第二行那个坑的门。

---

## 9. 交接:必须在核心机跑的

| # | 动作 | 为什么必须在那 | 前置 |
|---|---|---|---|
| A | M0 §2.2 三槽实测(每只手一次) | 手侧才有真实 payload | 无 |
| B | M4 §6.4 收割 dry-run + 实跑 | 存量 WorkItem 在那 | M4 代码已落 |
| C | M6 #1 双轨收口的数据合并 | `hermes-home/projects/*/memory.md` 在那 | M4 完成 |
| D | storage-convergence M2-exec | 同上,且本轮不重复排期 | 见那份 brief §11 |
| E | 批量动作后统一 `bm reindex` 一次 | 核心机实测 44.7s / 7 文件 | B/C/D 全部完成后 |

**本机(开发机)`hermes-home/` 只有 `kanban/`、`~/.oc/` 只有 `runner*` —— 没有任何存量数据。**
凡在本机看到"0 条记录"都不是 bug,是这台机本来就没有。

---

## 10. 不做什么(边界,防止执行时越界)

- **不给 `area` / `goal` 加 carrier** —— 它们不积累正文(ADR 0100「明确不做」)。
- **不给 `budget` 加 CI 门** —— 可读出,不拦改动(创始人裁决)。
- **不把 `record` / `session` / `usage` 收进 carriers** —— 前者是索引,后两者是控制面/观测。
- **不切 C3 的「人 / agent」两带** —— 本轮按 principal。
- **不动 `context-plane.md` 的章节号** —— 被 append-only 的 ADR 按号引用。
- **不碰 `MEMORY.md` / `USER.md` 的内容** —— Hermes 原生注入面,ADR 0021 红线。
- **不在写路径上同步 `bm reindex`** —— 44.7s。

---

*维护:本文是执行路径,做完就地勾;机制有变回 [`context-layers.md`](../design/context-layers.md) 改,别在这里改设计。*

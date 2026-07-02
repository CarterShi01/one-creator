> ⚠️ **历史调研档(去锚定,无权威)。** 一次性调研/落地记录/被取代的旧设计;系统现状以 docs/design/ 为准。

# ADR-as-code —— 决策标准化的全局认知 + 架构设计

> 🧭 **本文是早期设计认知;当前权威章节 = [`docs/design/idp-standards-layer.md`](design/idp-standards-layer.md)。** 模块 2026-06-24 由 `adr/` **正名 `records/`**(管四类记录,ADR 只一类);下文凡 `adr/` 指中央模块处均应读作 `records/`,凡 `docs/adr/` 是项目 runtime 不改名。
>
> 把"项目里不同角色对每次 event 的决策"做成**标准化、机器可校验、可溯源**的资产。
> 范式与 `team/` 同构:**标准定义一处(`records/`,声明+版本化)→ install 成机制 → 各项目 git 维护实际 ADR(项目粒度)**。
> 配套:[`role-capability-and-decision-records.md`](role-capability-and-decision-records.md) §5(ADR+Kanban 三层)· [`hitl-governance.md`](hitl-governance.md)(merge 门=ADR DoD)· [`records/README.md`](../records/README.md)(机制真相源)。
> 可信度:✅ 一手/官方 · 🟡 多源共识 · ⚠️ 设计推断。

---

## 0. 一句话
ADR-as-code = **决策与代码同住、同 PR 评审、CI 强制、状态机演化**;再叠 **YAML frontmatter + JSON Schema + CI validator** 就从"惯例"升到"可机器强制的标准";因为我们的角色是 **agent**,再叠 **Agent Decision Record(AgDR)的 provenance 字段**,决策就**可溯源、agent 可遍历**。

## 1. 为什么是标准化方向(docs-as-code 谱系)
- ADR 与代码同 repo(`docs/adr/`)、同 PR 评审、**CI 强制更新**——文档是一等公民([adr.github.io](https://adr.github.io/) / [Nygard](https://martinfowler.com/bliki/ArchitectureDecisionRecord.html))。
- **生命周期状态机**:`proposed → accepted → (superseded|deprecated|rejected)`;**永不删**,新决策回链旧的 → 演化链可追溯。
- 标准化的台阶:**位置+编号+模板(L1)→ 工具自动化(L2)→ schema+CI 校验(L3,机器可强制)**。

## 2. 三个标准化台阶(rigor 递增)
| 台阶 | 做法 | 开源代表 |
|---|---|---|
| **L1 惯例** | `docs/adr/0001-title.md` + MADR 模板,人肉纪律 | [MADR](https://adr.github.io/) |
| **L2 工具** | new/supersede/index/时间线、git 元数据抽取、静态站 | [Log4brains](https://github.com/thomvaill/log4brains) · adr-tools · pyadr |
| **L3 schema+CI** | **YAML frontmatter + JSON Schema + CI validator**,机器可校验/可查询 | **[Structured MADR](https://github.com/zircote/structured-madr)**(带 GH Action validator)· **[adr-architecture-kit](https://github.com/egallmann/adr-architecture-kit)**(project-scoped `validate`/`generate-index`)|

> 我们直接落在 **L3**:schema 采 Structured-MADR 思路,叠 AgDR provenance,自带轻量 validator(见 `idp-standards/records/scripts/`)。

## 3. Agent 维度(角色=agent,这条最贴)
**[Agent Decision Records(AgDR,me2resh)](https://www.me2resh.com/blog/agent-decision-records)** = ADR 的 AI 扩展:
- frontmatter 加 **`agent / model / session / trigger / deciders`** = **provenance**(哪个角色、什么模型、哪次会话/事件触发的决策)。
- **Y-statement** 一句话摘要 + options 表(强制显式对比)。
- **`depends_on / related_to` 当图的边** → agent 能遍历相关 ADR 拿全推理上下文。
- **ADR-first**:agent 先写 ADR 再写码,ADR 是 PR 交付物。研究([AgenticAKM](https://arxiv.org/html/2602.04445v1))证明多 agent(extract/retrieve/generate/validate)产的 ADR 质量更高。

→ 这把"不同角色对每次 event 的决策"变成**机器可读 + 可溯源 + agent 可遍历**。

## 4. 两层别混(机器层 vs 人读层)
| 层 | 是什么 | 住哪 | 谁产 |
|---|---|---|---|
| **机器/事件层** | 每个 agent 每次 event 的动作/意见/交接(带身份+时间+理由) | Hermes `kanban.db`(`task_events`/`task_runs`/`task_comments`,append-only,profile=角色)| 原生免费 |
| **人读/耐久层** | "为什么这么定"的长期结论(标准化 ADR) | 项目 repo `docs/adr/*.md` | agent 从机器层**蒸馏**,frontmatter 回链 kanban task |

## 5. 映射你的架构(1 Hermes 脑 × N 项目 + install→runtime)

```
            team/(团队)                        adr/(决策标准 ← 新一级目录)
声明层    roster.yaml + profiles/          schema/adr.schema.json(frontmatter)
(one-     scripts/install-team.sh          templates/(MADR+AgDR 模板 + seed)
 creator) reference/(vendored 参考)            scripts/{install-adr, validate-adr, gen-index}
                                            ci/(GH Action validator)+ README(机制/标准)
   │  install-team.sh                         │  install-records.sh <project-repo>
   ▼                                          ▼
runtime   hermes-home/profiles/<role>     <project>/docs/adr/*.md + 该 repo 的 ADR CI check + index
```

- **全局标准层** = `one-creator/idp-standards/records/`:**"项目里 ADR 怎么管"的机制 + 标准 + schema + 校验 + 模板 + install 脚本**,版本化、单一真相源。
- **install** = `install-records.sh <project>`:把模板 + CI 校验 + `docs/adr/` 骨架 + index 生成器**装进项目 repo**。
- **per-project runtime** = 各项目 `docs/adr/*.md` + CI(**项目粒度细节,随该项目 git 走**)。
- **脑侧** = `write-adr-from-decision` skill 升级成本 schema(MADR+AgDR frontmatter),装相关 profile;CI validator + merge 人工门把关(对齐 [`hitl-governance.md`](hitl-governance.md):ADR 在不在 = 架构卡 DoD)。

**一句话**:标准定义一处、install 成机制;决策内容各项目 git。与 `team/` 同范式。

## 6. 落地取向(glue-only,不自造)
1. **schema** 采 Structured-MADR 思路 + 叠 AgDR provenance 字段(见 `idp-standards/records/schema/adr.schema.json`)。
2. **validator** 自带轻量 python(frontmatter+schema 校验,任意 CI/pre-commit 可跑);可选接 adr-architecture-kit 出机器可查 index。
3. **index/时间线** 先 `gen-adr-index.py` 出 `docs/adr/README.md`;要站点再上 Log4brains。
4. **CI** = install 时落下的 GH Action(校验 frontmatter + 编号 + 状态链)。

## 7. 现状 / 下一步
- **已建**:`adr/` 骨架(schema/templates/scripts/ci/reference/README)。
- **已扩(ADR-0022/0023)**:设计文档 `docs/design/` 立为"当前状态单一真相源",ADR 降为按需查的档案(diff vs integral);`design_refs ↔ adrs` 双向 provenance 进 CI;ADR 轻量化(必填只剩 id/title/status/date + 一句话);过期 ADR 自动加历史 banner。
- **已扩(ADR-0026)**:设计文档成为本标准**第一类半边**——`schema/design-doc.schema.json` + `templates/{design-index,design-chapter}.md`;`install-records.sh` 一次 scaffold `docs/adr/` + `docs/design/` 两半;`validate-adr.py` + CI 校验设计文档 frontmatter。**本标准现在管"决策 diff + 设计 integral"一对**(目录沿用 `adr/` 不改名)。
- **已扩(ADR-0027/0028)**:调研档(`docs/research/`,去锚定的探索快照)成为**第三个被校验的工件类型**——`schema/research-doc.schema.json` + `templates/research-doc.md`;`validate-adr.py` 加 banner-presence lint(每篇首部必带 `⚠️ 历史调研档` / `📐 设计深挖`)+ CI 触发面加 `docs/research/**`。调研是**涌现的**,install 只装 schema、**不预铺空目录**(present 时才校验)。**上层抽象 = "项目知识归位 + 去锚定纪律":对 design(现状)/ adr(决策)/ research(调研)各上一道,守同一条铁律——现状只在 `docs/design/`。**
- **下一步**:① 升级 `write-adr-from-decision` skill 模板到本 schema · ② 在某真实项目(如 monge-ai)`install-records.sh` 跑一遍验证 · ③ 把 ADR DoD 接进 HITL 蓝图的 merge 门。

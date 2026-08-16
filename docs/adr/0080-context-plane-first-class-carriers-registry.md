---
id: "0080"
title: "Context 立为一级模块:承载注册表 carriers.yaml · records 收编为 carrier · 横切面不是第六域"
status: accepted
date: 2026-07-30
decision: "把散在五处的上下文承载(records 文档 / memory / runlog / artifact / semantic card)收进一个一级模块 `context/`,并新增 `context/core/carriers.yaml` 承载注册表作为它们的单一真相源:①**定位 = 横切面(plane)不是第六域(海拔)** —— 五域回答『工作怎么分配』,Context 回答『每一层的上下文用什么承载、按什么规矩流动』,二者正交;明确不新增 Cockpit 第六频道,消费面是各对象页的一段(与 evidence 同级)。②**carriers.yaml = 承载的出生控制 + `context_read` 合法 scheme 的单一真相源**:每条声明 `direction`(upward/downward/sideways/inward)· `substrate` · `scope` · `authority` · `read_scheme` · `lifecycle` · `owner_model` · `status` · 可选 `genres_ref`;新增承载必须先注册(同 genres.yaml 治文种的摩擦驱动升格纪律),`status: planned` 让『已声明未实现』在机检里可见而不是躺在 TODO 里。③**records 不推翻,收编为 carrier**:ADR 0049 D1(adr/→records/ 正名)继续有效,`genres.yaml` 降为 records carrier 的文种子注册表(经 `genres_ref` 指向),知识面六文种与 0057/0061 的全部规则零改动。④**目录形状照抄五域,零发明**:`core/`(声明+schema)· `materialize/`(模板与分发)· `.gen/`(契约快照)· `context-ops/`(验收)· `api.py`(唯一读门)· `README.md`。⑤**三层分离照 ADR 0069**:`context/` 只装声明,一份实例文档都不装;项目内 `docs/{design,adr,work,product,research}/` 与 `hermes-home/memories/` 原地不动(物化层),`context_reader.py`/`records_sweep.py` 留 brain-mcp(运行态)。⑥**部分取代 ADR 0049 的 D2 与 D7**:`idp-standards/` 伞目录退役(它事实上只有 records 一个住户),records 迁入 `context/`;『装 vs 跑』这条承重边界**保留不动**,由 `context/materialize/install/` 承担原 IDP 分发面。⑦**已装项目零破坏**:迁移只动中央源,项目内 runtime 路径与文件名(`docs/adr/scripts/validate-adr.py`、`gen-work-index.py`、`.github/workflows/adr-validate.yml`)一律不改名,沿用 0049 D1『docs/adr/ runtime 不改名』的同一条纪律;`install-records.sh` 保留为薄转发壳一个过渡期。⑧**消费侧三处跟进**:semantic cards 新增 `context` 命名空间(当前 8 个命名空间零覆盖上下文体系本身)· `context_read` 的 scheme 白名单从代码 if/elif 链改为读 carriers.yaml · Cockpit 经 `context/.gen/context-protocol.v1.json` 消费,不手编类型。"
why: "第一性:OC 的定义是『超级个体的上下文操作系统』,CLAUDE.md 写死『一切最终落在上下文管理』。但上下文这件事在仓库里**没有户口** —— records 躺在 `idp-standards/` 里当一个文档治理标准,memory 散在 `hermes-home/`,runlog 只在 TODO 里,artifact 归 Task,semantic card 归 brain-mcp/projection,五者互不知道对方存在、各有各的生命周期与读法。系统最承重的那个主题,是唯一没有一级模块的主题。第二,`context_read` 的合法 scheme 现在硬编码在 `context_reader.py` 的 if/elif 链里(memory/runlog/artifact),新增一个承载是改代码而不是加数据 —— 这与 genres.yaml 已经证明有效的『注册表当出生控制』纪律不一致。第三,ADR 0061 把工作面认作『records 标准的第二个平面』,是把一个**上下文架构问题**降格成了**文档治理问题**;concept-hierarchy 只画了消息(向上)与记忆(向下)两条横切,而工作面实际是缺的第三条 —— 横向,给同期的其他手/角色。三条横切共享同一本质:不持真相、指回老家、给某个接收者编译。第四,必须防两种失败:(a) 把 Context 做成第六域 → 与 task-plane §1.2『Records/Memory 横切五域,不与 Goal/Task 平级』和 concept-hierarchy 五海拔当场打架,且 Cockpit 会长出第六个频道把正交的东西塞进海拔;(b) 第二次正名 churn —— ADR 0049 才在 2026-06-25 把 adr/ 正名 records/,一个月内再改会显得体系不稳,故取『收编不推翻』:context 是模块名(服务的目的),records 是它的一个承载(治理动作),ISO 15489 对知识面六文种依然贴切。第五,破坏面可控是本决策成立的前提:`idp-standards/records/` 被 .gitmodules 四条 submodule 路径、oc-init.sh、validate_roster.py 双靶、六个 write-* skill 与 infra components 引用;把项目侧 runtime 路径钉死不改名后,破坏面收敛到中央源一处,可分阶段迁移并保留转发壳。"
design_refs: ["context"]
deciders: [founder, architect]
consulted: [dev, pm]
informed: [qa]
tags: [context, records, carriers, cross-cutting, idp, glue-only, rename, registry]
project: "one-creator"
agent: claude-code
model: claude-opus-5
session: "2026-07-30 创始人从『工作面到底是什么』一路追问到『它和 WorkItem 不是一个层面』,再到『把它升成一级公民 context/』"
trigger: "调研 ADR 0061 工作面落地实况时发现:机器全建好、CI 天天守、9 条红绿例绿,但工作面零住户;同期 WorkItem 创建面上线又在抢 spec.md 的职责 —— 根因是上下文这件事没有户口,被寄养在文档治理标准里"
supersedes: null
superseded_by: null
depends_on: ["0049", "0057", "0061", "0069", "0077"]
related_to: ["0022", "0023", "0026", "0027", "0028", "0076", "0078"]
kanban: ""
---

# 0080. Context 一级模块(承载注册表)

> **一句话(Y-statement)**:在「OC 自我定义为上下文操作系统、却唯独上下文这个主题没有一级模块 ——
> records 寄养在 `idp-standards/`、memory 散在 `hermes-home/`、runlog 只在 TODO、artifact 归 Task、
> semantic card 归 projection,五者互不相识;`context_read` 的合法 scheme 还硬编码在 if/elif 链里」的处境下,
> 面对「立第六域 / 只把 records 改个名 / 维持现状继续散着」等路,
> 我们决定**把 Context 立为一级模块(横切面,不是海拔),新增 `carriers.yaml` 承载注册表当单一真相源,
> 并把 records 收编为其中一个 carrier**,
> 以达成**上下文体系有户口可被机检、新增承载是加数据不是改代码、三条横切(向上/向下/横向)第一次同框**,
> 接受**一次中央源迁移 churn(含 4 条 submodule 路径手术)+ `idp-standards/` 伞目录退役**的代价。
> **硬边界:不新增第六域、不新增 Cockpit 频道、不动项目侧 runtime 路径与文件名、
> 知识面六文种与 0057/0061 规则零改动、ADR 0049 的『装 vs 跑』边界保留。**

## 为什么 / 取舍

| 选项 | 为什么不 |
|---|---|
| A(选中)一级模块 + carriers 注册表 + records 收编 | — |
| B 立为**第六域**(与 Goal/Project/Task/Team/Infra 平级) | 与 task-plane §1.2「Records/Memory **横切**五域,不是与 Goal/Task 平级的工作分配对象」当场冲突;Cockpit 会长出第六频道 = 把正交的横切塞进海拔,IA 必烂 |
| C 只把 `idp-standards/records/` 改名 `context/`,不加 carriers | 那只是第二次正名 churn(0049 才改过一次),没解决真问题:memory/runlog/artifact/semantic 仍各管各的,`context_read` 仍硬编码 |
| D 维持现状,只补 semantic card 和 `workdoc://` scheme | 补丁式;新增承载依旧改代码,「已声明未实现」依旧只能躺 TODO;而且 0061 把上下文架构降格成文档治理这个错位不会被修 |
| E 顺手把 `workflows/` 一起收进来 | workflows 是**编排声明**不是上下文承载;收了 `context/` 会变成杂物间,承载注册表的语义被稀释 |

**机制细节的单一真相源 = [`docs/design/2-interfaces/context.md`](../design/context-plane.md)**(canon: `context`);
本 ADR 只记决策与取舍。实施阶段与破坏面清单在
[`docs/briefs/context-plane-spec-and-implementation-plan.md`](../briefs/context-plane-spec-and-implementation-plan.md)。

## 与 ADR 0049 的关系(部分取代,不整篇作废)

| 0049 决策 | 本 ADR 的处置 |
|---|---|
| D1 `adr/` → `records/` 正名;`docs/adr/` runtime 不改名 | ✅ **继续有效**。records 成为 carrier 名;项目 runtime 路径继续不改名(本 ADR ⑦沿用同一纪律) |
| D2 认下 IDP 标准层 = `idp-standards/` + `team/` + `workflows/` | ⚠️ **部分取代**:「装 vs 跑」边界保留;`idp-standards/` 伞目录退役,其唯一住户 records 迁入 `context/`,分发面由 `context/materialize/install/` 承担 |
| D3 补 `docs/product/` 产品根 | ✅ 不动 |
| D4 CI 只守形 | ✅ 不动(carriers 校验同样只守形) |
| D5 schema/CI 不进 skill | ✅ 不动 |
| D6 分发先 vendor | ✅ 不动 |
| D7 伞目录名锁定 `standards/`,Phase 3 才建 | ⚠️ **取代**:不再建伞目录;上下文承载有自己的一级模块,其它标准件(将来的 lint/scaffold/security)出现时再各自定位 |

## 后果

- **好**:上下文体系第一次有单一真相源与机检位置;`status: planned` 让 runlog 这类「名字先在、机制待建」的缺口
  从 TODO 升为 validator/doctor 可见项(concept-hierarchy §1.2 那条被验证过的预言:名字不在代码里,前端就会退化);
  新增承载 = 往 carriers.yaml 加一条 + 实现读法,不再改 `context_reader.py` 的分支;
  ADR 0061 的工作面从「文档标准的第二平面」正位成「第三条横切」,与 WorkItem(工作流对象)的层级之争自然消解。
- **代价**:一次中央源迁移(含 `.gitmodules` 4 条 submodule 路径手术,是本次最高风险动作);
  `install-records.sh` 需保留转发壳一个过渡期;6 个 write-* skill 与若干设计章的路径引用要跟改;
  `idp-standards/` 退役会让若干 append-only ADR 的正文出现历史路径(**刻意不改 ADR** —— append-only 纪律优先,
  由本 ADR 与设计章承担「现在叫什么」的解释)。
- **不做**:不动 `card:` 字段、不落「故事↔WorkItem」映射、不做 WorkItem 命名迁移、不做能力矩阵 ——
  那些是 Context 立起来**之后**的第一批住户,不是前置条件。

## Verification

- **声明层**:`context/core/carriers.yaml` 合 `carriers.schema.json`;`context-ops/validate_carriers.py --selftest`
  对每条规则有红绿例(carrier 重复 / direction 非法 / read_scheme 重复 / planned 带实现声明 / genres_ref 死指针)。
- **读门**:`context/api.py` 的 `carriers()/carrier_refs()/read_schemes()` 与 goal/infra 的 api.py 同形;
  brain-mcp 侧改为消费它而非硬编码,切换后 `context_read` 对未注册 scheme 仍返回 `not_found`(不泄漏存在性)。
- **零破坏**:迁移后在一个 throwaway 项目跑 `install`,产出的 `docs/adr/` 目录树与文件名**逐字节等同迁移前**;
  已装项目的 `.github/workflows/adr-validate.yml` 不需任何改动即可继续绿。
- **回归**:`selftest_doc_lifecycle.py` 全绿(含工作面 9 例)· `validate-adr.py docs/adr` rc=0 ·
  `validate_roster.py` 的双 sources.yaml 靶更新后仍绿 · `records_sweep.py --selftest` 绿。
- **消费侧**:`context` 命名空间的 semantic card 过 `validate.py`/`build.py --check`/`inventory.py --check`;
  Cockpit 侧只经 `.gen/context-protocol.v1.json` 消费,无手编类型。

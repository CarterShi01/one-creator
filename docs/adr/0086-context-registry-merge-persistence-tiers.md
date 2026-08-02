---
id: "0086"
title: "Context 注册表合一:持久度三档(卡内/单期/长期)× archive|curated 取代 direction/lifecycle/plane;carriers.yaml 与 genres.yaml 合并,harvest 闭集从注册表派生"
status: accepted
date: 2026-08-02
deciders: [founder, architect]
tags: [context, registry, persistence-tier, harvest, mcp, resources, simplification, ci]
decision: "把 `context/` 的组织轴收敛为**持久度**一根,并把两张注册表合并成一张。①【持久度三档】卡内(Hermes 自足,零文档,**不入表**)→ 单期 `tier 1`(与一个 WorkItem 同生共死,关单即退役)→ 长期 `tier 2`(系统存续,住项目 repo)/ `tier 3`(跨任务累积,住脑侧机器)。**两个动词就是两次跃迁**:溢出即写下来 = 进 tier 1;关单即汇总留长期 = 上浮到 tier 2/3(实现 = `harvest`)。②【每档分两挡】`kind: archive`(全收 · 不可变)| `curated`(精选 · integral)。它不是新发明 —— `adr`(决策 diff,append-only)↔ `design`(现状 integral)与 `runlog`(无门槛全收)↔ `memory`(promote-gate)**是同一个模式在两档重复**,此前用两套词写在两个文件里。③【`direction` 是持久度的错名,删】`upward/downward/sideways/inward` 真正在问的是『活多久 + 给谁编译』;『给谁』那半已归 `annotations.audience`(0085 ⑦),剩下那半就是 tier。四值零消费,且其定义表已随 `82e2c42` 从 context-plane §1.1 删除 —— 字段留着就是指向空气。同理删 `lifecycle`/`owner_model`(塌进 `kind`)、`substrate`/`scope`/`authority`(零消费)、`read_scheme`(scheme 从 `uriTemplate` 前缀派生)、`genres_ref`(合并后无子表可指)、entry 级 `title`。④【合并的刀口在『条目 / 访问』,不在『两表首尾相接』】旧 `carriers.yaml` 混装了两类东西:`records` 那一行**从来不是一种上下文**,是 9 个文种共用的**读法**(它的 `genres_ref` 指向真条目表就是证据);`artifact`/`memory`/`runlog`/`semantic` 才既是条目又自带访问声明。故新表分两段:`templates:`(5 条 MCP Resource Template = `records` 那行的正身)+ `entries:`(13 条条目,9 文种 + 4 store)。**这一刀顺带消掉两个耦合**:`read_scheme` 唯一性约束改为 `entries[].id` 唯一(9 个文种共享 `repo://` 不再是抢 scheme,而是指向同一条模板);`resource_templates()` 的注册表门控消失(此前『替代品是被替代物的依赖』)。⑤【`form: doc | store` 判别式】不是所有上下文都是文档。用显式判别式而非隐式 null 约定:`doc` ⇒ 条件必填 `dir`+`schema`;`store` ⇒ 条件**禁止**这三键出现(不是留空,是非法)。此前 `semantic` 用 `read_scheme: null` 表达『无读法』,结果被每个 scheme 集合静默排除。⑥【`plane` 可以死】`plane == \"work\"` 精确等价于 `tier == 1 ∧ form == \"doc\"`,`plane == \"knowledge\"` 等价于 `tier == 2 ∧ form == \"doc\"`。**两面一协议可从 tier+form 无损复原**,由 `api.doc_ids(tier=...)` 与 `validate_registry.py --selftest` 常驻断言 —— 这是 ADR 0061 规则零改动的**机器证明**,不是承诺。⑦【`harvest` 闭集从注册表派生】= 全部 entry 的 `harvest` token(派生)+ `harvest_specials` 的 token(声明:`todo` 不是上下文、`none` 不是去向)。此前硬编码在 `work-doc.schema.json` / `validate-adr.py` / `workitem_service.py` **三处**,漏改一处即静默漂移。schema 从此只守形状(`^[a-z][a-z0-9-]*: *\\S`),闭集交 validator 查册。**不能纯从 tier/kind 推**:`memory` 的 token 是 `learn`(写的是动作不是落点)、`semantic` 是 tier2 curated 但结构上收割不了(编译产物)、`product`/`runbook`/`reference` 在 tier2 却刻意不在闭集。⑧【目录随模型改名 + 机检钉住】`materialize/templates/knowledge/` → `durable/`,`work/` → `single/`;新增不变量 `tier==1 ⇒ templates/single/`、`tier==2 ⇒ templates/durable/`,**目录结构再也无法与模型漂移**。⚠️ install 落到项目侧**仍是 `<ADR>/templates/work/`**(ADR 0049 D1:项目侧 runtime 不改名)—— 源侧表达新模型,项目侧保持稳定,由 `install-context.sh` 的映射衔接。⑨【顺修两条 CI 用不同规则书校验同一棵树】`docs/adr/{scripts,*.schema.json,templates/work,注册表}` 是 `install-context.sh` 的**输出**(本仓装自己),不是手抄副本;`c98e7c2` 只改源侧没重跑 install,导致 `adr-validate.yml` 用**前-0085** 的 validator 守 `docs/**`,而两条 CI 的触发路径**不重叠**。结果:`harvest` 与 `report_kind` 的执法在它们本该治理的那棵树上完全缺席。修法是**重新同步 + 在 `context-validate.yml` 加漂移门**(`git diff --exit-code -- docs/adr/`),不是删副本。⑩【harvest 闭集无条件执法】`validate-adr.py` 的闭集检查此前在 `else:`(无 jsonschema)分支里,而 CI 装了 jsonschema —— 真正执法的是 schema pattern。放宽 pattern 若不同时把该段提出来,执法会**静默消失且 CI 全绿**。已提为无条件执行,与 schema 双保险。"
why: "第一性:ADR 0085 ⑦ 裁定 `carriers.yaml` 退役,但落地只做了加法 —— 替代品(`RESOURCE_TEMPLATES`)落地、旧的一件没删,而且 `api.py:167-173` 让**替代品成为被替代物的依赖**(scheme 不在注册表里的模板被静默丢弃)。这一层因此比改造前更大:两个读面、两套词汇、一个 reader。0086 是把那次退役**执行到底**,不是推翻它。第二,复杂度可考证地来自三处叠加:① 模块是被改名的(`git` 证实 `idp-standards/records/` → `context/` 由 `ddbaed5` 完成,`idp-standards/` 历史上只装过 `records/` 一个子树,目录改名内容没动,而 records 的 canon 从未跟着搬);② `context_read` 建成 MCP **Tool** 而非 **Resources**,凡 Resources 白送的能力全部手搓,**每手搓一次就多一个自造词**(7 个词里 6 个零消费者);③ 分类学血统是 spec-kit/BMAD 的文档标准本体论,不是从『溢出』推导来的。第三,canon 自带的判据给出了删字段的尺:`context-plane.md` §2.3 明写『从溢出推,`divisions`/`external`/`dir` 一个都推不出来』—— 拿这把尺量,`direction`/`lifecycle`/`owner_model`/`substrate`/`scope`/`authority` 同样推不出来。曾拟的第四档(『系统存续』vs『跨任务累积』)也被这把尺判掉:它俩差的是 scope(project vs global),不是持久度,故 tier 2/3 同属『长期』。第四,合并的刀口是审计出来的而非设计出来的:逐行看 `carriers.yaml` 才发现 `records` 与其余四条**不是同类** —— 前者是纯访问声明,后者是条目。按『条目/访问』重切,`read_scheme` 唯一性与模板门控两个历史包袱同时消失。第五,`harvest` 的三处硬编码不是理论风险:`c98e7c2` 已经让它在安装态失效过一次,而且**没有任何红灯**。把闭集变成派生的,这类漂移在结构上不可能。第六,目录里 `knowledge`/`work` 是旧『两面』词汇被刻进了树;改名后目录本身就在讲三档模型,并且能被 validator 钉住 —— 概念与结构不再靠人记得对齐。"
design_refs: ["context-plane", "concept-hierarchy", "idp-standards-layer"]
project: "one-creator"
supersedes: null
superseded_by: null
depends_on: ["0085", "0080", "0081", "0061", "0069", "0062", "0057", "0049"]
related_to: ["0026", "0027", "0028", "0078", "0079", "0084"]
kanban: ""
---

# 0086. Context 注册表合一(持久度三档)

> **本 ADR `amends` 0085,不是 `supersedes`。** 0085 的 ①-⑥ 全部保留且是本决策的前提;
> ⑦⑧⑨ 是**执行到底并修正落法**,不是推翻。整篇作废会毁掉 0085 里那批实证
> (A2A spec 引证、Hermes 卡内自足取证),那些仍然成立。故 `0085.superseded_by` 保持 `null`。

## 对 ADR 0085 九条决策的逐条处置

| 0085 决策 | 处置 |
|---|---|
| ① 三层归属(A2A 传 / MCP 读 / OC 两动词) | ✅ 保留,是本 ADR 的前提 |
| ② `contextId` = WorkItem id | ✅ 保留 |
| ③ 文档 = 溢出 | ✅ 保留,**并给出坐标**:溢出 = 进入 tier 1 |
| ④ 两阶段生命周期 | ✅ 保留,**并给出坐标**:关单汇总 = tier 1 → tier 2/3 |
| ⑤ `context_read` 改 MCP Resources | ✅ 保留(已部署,`2026-08-02-core-catchup-deploy/005-core-report.md` §7 为证:`mcp 1.26.0` · `.resource: True` · 5 模板挂上并回显 annotations) |
| ⑥ 不是所有资源都走 MCP | ✅ 保留 |
| ⑦ `carriers.yaml` 退役 | ⚠️ **执行并修正**:退役方式不是「删表」而是「与 `genres.yaml` 合并成按 tier 组织的单表」;`records` 那一行降为 `templates:` 段;`scope`/`authority` 也一并删(0085 只点名了 `substrate`/`lifecycle`/`owner_model`) |
| ⑧ 文种降 label | ⚠️ **修正落法**。0085 原文说「复用 `workitem/core/labels.yaml` 的 dimension 机制」,但落地并未如此(`genres.yaml` 注释自陈「闭集语义由本列表本身承担……不另起一套机制」)。本 ADR 把这个既成事实**追认为决策**:label 机制是给「一个对象的多个正交标签」用的,文种是「对象本身的类型」,不同层 |
| ⑨ 激活三条骨架 | ✅ 保留,**并把 `harvest` 从硬编码改为从注册表派生** |

## 明确不做(本轮边界)

- **不扩 `harvest` 闭集** —— `product`/`runbook`/`reference` 在 tier 2,原则上可以是关单去向,
  但扩它是**行为改变**,须单独裁决。
- **不改 `report_kind` 闭集**(`qa|review|handoff|acceptance` 不动)。
- **不动 `parse_ref`/`build_ref` 的 ref 语法** —— 唯一变化是不再返回 `carrier` 键
  (合并后 `repo://` 对应 9 条 entry,scheme→条目不再 1:1,该键已无法唯一确定;全仓零消费者)。
- **不动 `context_resources_api.py` 的装饰器形状** —— 改由新增不变量 ⑫ 用文本断言钉住
  (`uriTemplate` 必须在该文件源码里逐字出现;形状错则 `:8932`/`:8933` 起不来)。
- **不动 records 规则**(ADR 0061 硬边界)—— 只改分类的表达形式,规则零改动,有机器证明(⑥)。
- **不新增 tier 0 条目** —— schema 的 `tier` enum 是 `[1,2,3]`,加它必须先改 schema(出生控制)。
- **不删 `context/reference/skills/`** —— 那 3 份 vendored 上游 skill 是
  `idp-standards-layer.md` §9 的对账证据(而 §9 支撑 0085「不自造」的立场),且不在任何 CI 路径上。

## 后果

**好的:**
- 描述这一层的词汇轴从 3 套互不相认(`direction`/`lifecycle`/`plane`)收成 **1 根 + 1 个二值 + 1 个判别式**;
  注册表 2 张 → **1 张**;字段 17(跨两表)→ **~10**;自造词删 6。
- `harvest` 从「手维护的三份拷贝」变成「从表派生」,该类漂移结构上不可能。
- 两条 CI 的规则书对齐,并有**漂移门**常驻 —— 不再靠人记得重跑 install。
- 目录结构被 validator 钉在模型上(`tier ⇒ template 前缀`)。

**代价:**
- 行数只降约 11%(4576 → ~4100)。**这是刻意的** —— 文档的模板/schema/校验器(~2600 行)
  全部保留,因为它们是长期档,是 context 的正当组成部分,不是寄居者。收益在概念面不在体积。
- 已装出去的项目仍带旧名 `genres.yaml`。`validate-adr.py` 留了迁移期 fallback
  并打 warning(不阻塞);重跑 `install-context.sh` 即迁移。**该 fallback 需要一个退役期限**,
  已记 `docs/TODO.md`。
- `WorkItemService.HARVEST_DESTINATIONS` 在类定义期读注册表 —— 注册表坏了 brain 起不来。
  这是刻意的(与读门 fail-loud 同纪律),但它把注册表提升成了 brain 的启动依赖。

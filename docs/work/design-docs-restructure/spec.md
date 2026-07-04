---
doc: spec
title: "存量设计文档全量重构(38 篇:漂移审计 → 逐域合并/退役/降指针)"
status: done
owner: architect
card: "design-docs-restructure"
harvest:
  - "design: 34 篇现状文档即积分产物(38→34;路径锚点警告清零;5 口径冲突按拍板统一;5 僵尸退役/改现状)"
  - "adr: 无新决策(沿 0057/0061 既有机制;创始人拍板 8 项固化于 plan.md,随单元退役历史在 git)"
  - "learn: 锚点存在性检查已常驻 validator+selftest(机制自执行);教训『改文档顺手验存量锚点』见批5 commit"
  - "todo: 无新增活项"
prd_ref: []
summary: "治 0057 未覆盖的存量病:活文档之间内容重叠 + 与代码漂移;审计→拍板→逐域手术三步,一域一 PR"
---
<!-- source: spec-kit@bba473c:templates/spec-template.md(工作面模板;本单元由 /goal 直驱,无看板卡,card=slug 占位,正式推进可挂真卡 rename) -->

# Spec:存量设计文档全量重构

## 0. 产品锚(为什么做)

- `prd_ref`:空(docs/product/ 根未出生)。锚在创始人原始诉求"文档=agent 时代的上下文本身",与 ADR 0057 审计遗留:0057 治了**死活**(design/ 零删除、21/47 脱册、6+ 真相源无仲裁 → status/canon/生成索引),但**没治活文档之间的内容重叠 + 与代码的漂移**。本单元 = 0057 诊断的自然延续,补上"内容级"这一刀。

## 1. 用户故事(按优先级,每个独立可验)

### 故事 1 - 漂移审计(P1)🎯 最小增量

对 docs/design/ 全部 38 篇,产出一份**只读**漂移台账:每篇的 file:line 锚点存活情况、每章节 ✅一致/⚠️漂移(引原句+代码真相)/❓不可验证、跨文档重复段落、疑似已完成计划(🧟)。

**为什么 P1**:不摸清病灶范围就动刀=拿全量的力气赌 1/3 才需要动的文档;台账把"怕大改"变成有边界的清单。
**独立验证**:台账覆盖 38 篇,每篇三态齐全,重复矩阵与失效锚点清单可复核。**零文件改动**。

### 故事 2 - 合并地图拍板(P1)

创始人拿台账,逐 canon 域决定:谁并入谁 / 谁降 canon_ref 附属 / 谁退役删除。这是创始人判断(真相源取舍),不可委托。
**独立验证**:每个 canon 域有一条明确裁决 + 目标 canonical。

### 故事 3 - 逐域手术(P2)

按拍板逐域执行:合并重复 + 修漂移 + 删退役 + 刷 last_reconciled + 索引再生成 + CI 绿。**一域一 commit**,先试点小域(学习域 2 篇)校准 agent 手术质量,够再上 team 重灾区(6 篇)。
**独立验证**:每域独立 commit 可回滚;域内 canonical 唯一、重复降指针、无失效锚点、validator 绿。

## 2. 边界情况

- 手术引入新漂移(改措辞丢锚点)→ 逐域小 diff + 每域跑 validator + 人审兜底。
- 域内 canonical 之争无解 → 升级为创始人拍板(故事 2 的活),不在手术里自决。

## 3. 需求

- **FR-001**:审计只读,不改任何 design 文件(故事 1)。
- **FR-002**:每域手术后 validator strict 绿 + 三索引(adr/design/work)无 diff。
- **FR-003**:退役文档同 PR 删除或搬 research/(0057 死门),不留 done 计划在 design/。
- **FR-004**:每篇改动刷 last_reconciled 为手术日。

## 4. 成功判据(可度量)

- **SC-001**:38 篇无失效代码锚点(或失效项已修/标注)。
- **SC-002**:每 canon 域恰好一篇 canonical,重复段落降为 `<!-- design-ref -->` 指针。
- **SC-003**:每域独立 commit + CI 绿 + 可回滚;全程 last_reconciled 刷新。

## 5. 范围外

- 顶层 runbook/reference 重构(另单元);docs/product/ 根出生(另事,pm);ADR/research 档案(冻结,不动)。

## 6. 关联

- 上游:ADR 0057(生命周期机制)· ADR 0061(工作面,本单元吃其狗粮)· idp-standards-layer.md §10-11
- 同单元:tasks.md(七域审计计划)· report-audit.md(台账,审计回来落)

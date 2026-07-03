---
doc: spec
title: "落地 ADR 0061:records 工作面(两面一协议)全链实施"
status: done
owner: pm
card: "0061"
harvest:
  - "adr: 0061(决策八条全量,accepted)"
  - "design: idp-standards-layer.md §11 + onboarding.md §4(现状已积分)"
  - "learn: 教训上浮 CC 记忆 records-work-plane-landed;挖矿坑存 learn-from-spec-kit/bmad 沉淀日志"
  - "todo: CI 引用完整性检查常驻化 → docs/TODO.md"
prd_ref: []
summary: "把 ADR 0061 的八条决议按 G1-G5 五波落进 idp-standards/records + team/core + 分发/脑侧;本单元即工作面第一个住户(狗粮)"
---

# Spec:落地 ADR 0061(records 工作面)

## 0. 产品锚(为什么做)

- `prd_ref`:空 —— `docs/product/` 根尚未出生;本单元的"为什么"锚在 ADR 0061 的 why(其一便是:prd_ref 强制边将倒逼 product 根出生)。product 首条 PRD 立起后,回填。

## 1. 用户故事(按波次,每波独立可验)

### 故事 1 - 借用与模板(G1,P1)✅
miner 形制进 records/reference(注册表+镜像+sync)+ 4 个工作面模板 vendor(带 provenance)。
**独立验证**:sources.yaml 合 schema;sync 幂等;validate-adr 61/61 绿。

### 故事 2 - 机制(G2,P1)✅
genres 注册表 + work-doc schema + validator 工作面刀头 + gen-work-index + selftest 19 例 + CI 扩面 + design §11。
**独立验证**:selftest 双布局全绿;gen-work-index 幂等;索引 diff 门绿。

### 故事 3 - 劳动层(G3,P1)
5 个 write/protocol skill + 2 miner 注册绑定;records-protocol@tier:0;validate_roster 4e 双靶 + 4g owner↔bind。
**独立验证**:validate_roster PASS + 4g 红例真咬;tier-0 三手货架含 records-protocol;本单元自身过 validator。

### 故事 4 - 分发(G4,P2)
install-records 装两面 + 修漏拷 bug(G2 又添三件:gen-work-index/work-doc.schema/genres.yaml)+ oc-init 接入含 T1 地板(惰性 git init)。
**独立验证**:throwaway 项目端到端绿(CI 引用完整性回归)。

### 故事 5 - 可达性(G5,P2,脑侧)
registry substrate 声明 + doctor 漂移校验 + dispatcher 派发硬门 + sweep 兜底;部署 runbook 留人工。
**独立验证**:派发门红绿例;无 GitHub 的 T1 项目 sweep 真出结果;e2e 不回归。

## 2. 成功判据

- **SC-001**:五波全绿且 0061 flip accepted 合 master;
- **SC-002**:本单元作为第一个工作面住户走完整生命周期(→done→harvest→integrated→退役),机制自证。

## 3. 范围外

- 存量 37 篇设计文档重构(独立任务,用本机制当工具);product/ 首条 PRD 的内容(另一单元)。

## 4. 关联

- ADR 0061 · design:idp-standards-layer.md §11 · 波次详情:tasks.md

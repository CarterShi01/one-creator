---
doc: tasks
title: "ADR 0061 落地五波任务表(G1-G5)"
status: in-progress
owner: architect
card: "0061"
summary: "G1✅ G2✅ G3✅ G4✅;剩 G5 脑侧可达性;完成记录随波回填"
---

# Tasks:落地 ADR 0061

**输入**:`spec.md` + ADR 0061(决议八条)。执行手按波领,完整 prompt 在创始人会话中已存档。

## Phase 1:故事 1 - 借用与模板(G1)✅

- [x] T001 records/reference 升 miner 形制(sources.yaml+schema+sync-source.sh)
- [x] T002 spec-kit@bba473c、bmad@ce65425f submodule 镜像
- [x] T003 miner skill ×2(learn-from-spec-kit / learn-from-bmad)
- [x] T004 templates/work/{spec,plan,tasks,report}.md vendor(provenance 头)+ 知识面模板平移 knowledge/

### 完成记录(G1)
- **完成说明**:commit `f041854`;不挖硬边界落注册表 note。
- **坑**:BMAD v6 路径大迁移(story 模板在 src/bmm-skills/4-implementation/);spec-kit tasks 模板的 SAMPLE 段是 CLI 生成指令须改写。

## Phase 2:故事 2 - 机制(G2)✅

- [x] T010 genres.yaml(+schema)文种注册表(知识 6 + 工作 4)
- [x] T011 work-doc.schema.json(status 五态;done/integrated⇒harvest;spec⇒prd_ref)
- [x] T012 validator 工作面刀头(五红二警)+ selftest 9 例
- [x] T013 gen-work-index.py(幂等,AUTO 标记)+ CI 双份扩 docs/work/**
- [x] T014 design §11 + adrs 挂 0061 + 索引再生成;vendor 双份同步

### 完成记录(G2)
- **完成说明**:commit `2bc3ed3`;spec 空 prd_ref 定为 warn(product/ 未出生,D4 只守形);owner↔bind 留 team 侧(G3);真孤儿检测留脑侧(G5)。

## Phase 3:故事 3 - 劳动层(G3)✅

- [x] T020 skill ×5:write-spec/write-plan/write-tasks/write-report/records-protocol(write-prd 已存在,跳过)
- [x] T021 resources.yaml 注册 ×7(含 2 miner;records-protocol 打 tier:0 + tags:[system])
- [x] T022 roster 绑定:pm+write-spec · architect+write-plan/tasks/2-miner · qa/code-reviewer+write-report
- [x] T023 validate_roster:4e 双靶(records/reference 注册表)+ 新 4g 文档 owner↔bind 不变式
- [x] T024 gen-profiles 重物化 + 本单元登记(狗粮)

### 完成记录(G3)
- **完成说明**:见本波 commit;4g 红例真咬(owner 改 sales → FAIL)后还原;miner 绑 architect(标准维护者)而非 team-builder(消费者归位)。
- **坑**:E5 孤儿规则——资源注册即须绑定,miner 注册后必须同波绑角色。

## Phase 4:故事 4 - 分发(G4)

**内嵌上下文**:要动 `idp-standards/records/scripts/install-records.sh`(cp 清单补 selftest_doc_lifecycle.py/gen-design-index.py[0057 漏拷]+gen-work-index.py/work-doc.schema.json/genres.yaml[G2 新增]+templates/work/;OC_DOC_LIFECYCLE_STRICT 参数化)+ `team/materialize/install/oc-init.sh`(调 install-records;无 .git 惰性 git init=T1 地板,0061 ⑨已拍板)。验收=throwaway 端到端 [Source: docs/adr/0061 ⑧⑨ · spec.md 故事4]。

- [x] T030 修 install-records cp 清单 + strict 参数化
- [x] T031 install 工作面(模板/schema/genres/gen-work-index;docs/work 不预铺,守涌现纪律)
- [x] T032 oc-init 接 install-records + 惰性 git init(1b/1c 步)
- [x] T033 throwaway 项目端到端(E2E 七段:直装/CI 引用完整性/脚本真跑/建单元/重装幂等/oc-init 隔离/重跑幂等)

### 完成记录(G4)
- **完成说明**:cp 清单补 6 件(0057 漏拷 gen-design-index/selftest + ops-doc.schema[E2E 新抓] + G2 三件);strict 经 __OC_STRICT__ 占位参数化(新装默认 0,OC 母仓 1);oc-init 加 1b(T1 地板 git init)/1c(install-records)两步,幂等重跑验证过;HERMES_HOME 环境隔离测 oc-init 全动词,未碰 live。
- **坑**:E2E 又抓到第三件漏拷(ops-doc.schema.json)+ design-index 种子模板缺 status 必填(0057 加 required 时模板没跟)——"CI 引用完整性回归"这步该进 CI 常驻(留 G5 后评估)。
- **存量补装清单(只列不动,待创始人拍板)**:本机 creator-mesh / oc-e2e-demo / agentic-infra 均无锚未装(T1+);容器/oc-hands-workspace 侧项目(idea-factory、monge-ai 等)不在本机可见,补装时逐个跑 install-records 即可(幂等,不覆盖既有内容)。

## Phase 5:故事 5 - 可达性(G5,脑侧,最后单独审)

**内嵌上下文**:registry(hermes-home/projects/<slug>/project.yaml 加 substrate,projects_registry.py 推导)+ doctor 漂移检查 + dispatcher 派发硬门(先出挂点分析再动)+ sweep 兜底(借 0059 单采集)。红线=不自行部署/restart,部署 runbook 留人工 [Source: docs/adr/0061 ⑨ · spec.md 故事5]。

- [ ] T040 registry substrate 字段 + doctor 漂移校验
- [ ] T041 dispatcher 可达性硬门(挂点分析先行)
- [ ] T042 sweep 兜底(扫 registry 本机项目跑各 repo validator)
- [ ] T043 e2e 回归 + 部署 runbook 段

## 收尾

- [ ] T050 0061 flip accepted;本单元 done → harvest(决策已在 ADR/design;教训→/learn 候选)→ integrated → 退役(机制自证,SC-002)

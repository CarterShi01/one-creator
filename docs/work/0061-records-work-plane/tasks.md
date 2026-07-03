---
doc: tasks
title: "ADR 0061 落地五波任务表(G1-G5)"
status: done
owner: architect
card: "0061"
harvest:
  - "adr: 0061(决策八条全量,accepted)"
  - "design: idp-standards-layer.md §11 + onboarding.md §4(现状已积分)"
  - "learn: 教训上浮 CC 记忆 records-work-plane-landed;挖矿坑存 learn-from-spec-kit/bmad 沉淀日志"
  - "todo: CI 引用完整性检查常驻化 → docs/TODO.md"
summary: "五波全毕(G1-G5✅);待创始人部署(runbook 在 Phase5)+ 0061 flip accepted + 本单元退役收割"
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

- [x] T040 registry substrate 字段 + doctor 漂移校验
- [x] T041 work_next 可达性硬门(挂点分析先行,见完成记录)
- [x] T042 sweep 兜底(扫 registry 本机项目跑各 repo validator)
- [x] T043 回归(brain-mcp selftest 12/12 + doctor selftest + sweep/gate 各自红绿例)+ 部署 runbook 段

### 完成记录(G5)
- **挂点分析结论**:①substrate 落 projects_registry(_FIELDS+derive_substrate,ensure 时"派生缓存可推导即刷新",区别于其他字段只补缺失);②派发门挂 **work_next**(领活的唯一入口,brain-mcp L2 意图层)而非 Hermes 原生 dispatcher——手拉卡的缝是 OC 自己的码,零 vendor 侵入;③手的 locality 三级判定:实例 env OC_HAND_LOCALITY > 客户端 IP 启发(loopback/docker 网段/OC_TS_IP/OC_LOCAL_IPS=local)> 未知 fail-open 当 local(OC_REACH_GATE=strict 收紧);④漂移检查与 sweep 不进 doctor 硬编码,走 system.yaml `cmd:` 数据驱动(0058 纪律),顺手把 check_cmd 钉到 repo 根。
- **交付**:reachability.py(门,15 红绿例)+ records_sweep.py(--drift 漂移即红 / --sweep 恒 rc0 只报告,9 例)+ system.yaml 两组件 + selftest_reachability 进 vendor-free 子集;真跑演示=无 GitHub 的 T1 项目经临时 registry → substrate 推导 t1 → drift 绿 → sweep 在其 repo 内跑 validator 绿。
- **顺修**:selftest_team 陈旧断言(codex 席位 7-3 进 roster 未触发 brain-mcp CI path → 静默腐化,"codex 角色=空"已不符现实)更新为 contains dev-codex。
- **诚实边界**:①真孤儿检测(卡已关 work 文档还活)需联看板,未做;②本机无 vendor/hermes_cli,e2e/ 70 例需部署机,回归以 vendor-free 12 selftest + 各红绿例代替,部署机上按下方 runbook 补跑;③locality 的 IP 启发是近似(经代理/端口转发时失真),精确档位靠 OC_HAND_LOCALITY 实例声明。

### 部署 runbook(G5,创始人手动;代码已在 master 前不生效)
1. live 主 worktree `git pull`;
2. **brain-mcp 重启**(server 代码变了):`docker compose … up -d --force-recreate <brain-mcp 服务>`(改 env 必须 --force-recreate,老坑);
3. (可选,推荐)给**远程手专用**的 brain-mcp 实例 compose env 加 `OC_HAND_LOCALITY=remote`(IP 启发之上的确定性声明);本机混用实例不设,靠 IP 启发;
4. doctor 无需重启(每轮重读 system.yaml),下轮 cron 自动带上 records 两检查;手动先验:`python3 infra/ops/doctor.py --no-alert`;
5. 存量项目 registry 刷 substrate:逐个 `python3 brain-mcp/registry/projects_registry.py ensure <slug> <workdir>`(或等 drift 检查报红逐个修);
6. 部署机上补跑 e2e:`bash brain-mcp/run-selftests.sh`(vendor 在 → 全量)+ e2e/ 既有用例。

## 收尾

- [x] T050 部署+flip accepted+退役(创始人授权一口气执行,2026-07-04)
